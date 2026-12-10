---

### 2. `soc_limiter.py` (Version `2.1` – mit sicherer Auto-Erkennung für `/Io/ForceChargingOff`)

```python
#!/usr/bin/env python3
import sys
import re
import time
import signal
import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

DBusGMainLoop(set_as_default=True)
sys.path.insert(1, '/opt/victronenergy/dbus-systemcalc-py/ext/velib_python')
from vedbus import VeDbusService
from settingsdevice import SettingsDevice

HYST = 2.0
BMS_DELAY_MS = 5000
DEF_NAME = 'Ladebegrenzung'


def gval(b, s, p, d=None):
    try:
        return b.call_blocking(s, p, 'com.victronenergy.BusItem', 'GetValue', '', [])
    except Exception:
        return d


def sval(b, s, p, v):
    try:
        b.call_blocking(s, p, 'com.victronenergy.BusItem', 'SetValue', 'v', [v])
        return True
    except Exception:
        return False


def bat_srv(b):
    try:
        for n in b.list_names():
            if n.startswith('com.victronenergy.battery.'):
                return n
    except Exception:
        pass
    return None


def get_soc(b):
    v = gval(b, 'com.victronenergy.system', '/Dc/Battery/Soc')
    if v is not None and not isinstance(v, (list, tuple)):
        return float(v)
    bs = bat_srv(b)
    v = gval(b, bs, '/Soc') if bs else None
    if v is not None and not isinstance(v, (list, tuple)):
        return float(v)
    return None


def is_valid_num(v):
    return v is not None and not isinstance(v, (list, tuple, dict, str, bytes))


def cln_sw(r):
    s = re.sub(r'\s*·\s*(0\s*A|Aktiv|Bereit|Aus)\s*$', '', str(r or ''), flags=re.I)
    s = re.sub(r'\s*\(\d+\s*%\)\s*$', '', s).strip()
    return s if s else DEF_NAME


def cln_bms(r):
    return re.sub(r'\s*·\s*Limit aktiv\s*\(\d+\s*%\)\s*$', '', str(r or '')).strip()


def fmt_lbl(base, tgt, en, paused):
    st = 'Aus' if not en else ('Aktiv' if paused else 'Bereit')
    return f"{base} ({tgt} %) · {st}"


def main():
    b = dbus.SystemBus()
    for _ in range(15):
        if not b.name_has_owner('com.victronenergy.switch.soc_limiter'):
            break
        time.sleep(0.2)
    else:
        sys.exit(0)

    cfg = SettingsDevice(
        bus=b,
        supportedSettings={
            'enabled': ['/Settings/SoCLimiter/Enabled', 1, 0, 1],
            'target': ['/Settings/SoCLimiter/TargetSoc', 80, 5, 100],
            'saved_curr': ['/Settings/SoCLimiter/SavedMaxCurrent', -1.0, -1.0, 1000.0],
            'custom_name': ['/Settings/SoCLimiter/CustomName', DEF_NAME, 0, 0],
            'bms_name': ['/Settings/SoCLimiter/BmsBaseName', '', 0, 0],
            'bms_blocked': ['/Settings/SoCLimiter/BmsBlocked', 0, 0, 1],
            'bms_mosfet': ['/Settings/SoCLimiter/EnableBmsMosfet', 1, 0, 1],
        },
        eventCallback=None,
    )

    st = {
        'enabled': 1 if int(cfg['enabled']) else 0,
        'target': max(5, min(100, int(cfg['target']))),
        'base': cln_sw(cfg['custom_name']),
        'paused': False,
        'seq': 0,
    }
    s = VeDbusService('com.victronenergy.switch.soc_limiter', register=False)

    def set_bms_chg(allow):
        bs = bat_srv(b)
        if not bs:
            return
        cur = gval(b, bs, '/Io/ForceChargingOff')
        if not is_valid_num(cur):
            return
        if not allow:
            if int(cfg['bms_mosfet']) == 1:
                if int(cur) != 1:
                    sval(b, bs, '/Io/ForceChargingOff', dbus.Int32(1))
                cfg['bms_blocked'] = 1
        elif int(cfg['bms_blocked']) == 1:
            if int(cur) != 0:
                sval(b, bs, '/Io/ForceChargingOff', dbus.Int32(0))
            cfg['bms_blocked'] = 0

    def sync_bms(act, tgt):
        bs = bat_srv(b)
        if not bs:
            return
        cur = gval(b, bs, '/CustomName', '')
        base = cln_bms(cur)
        if base:
            if str(cfg['bms_name']) != base:
                cfg['bms_name'] = base
        else:
            base = cln_bms(cfg['bms_name']) or cln_bms(gval(b, bs, '/ProductName', 'BMS'))
        want = f"{base} · Limit aktiv ({tgt} %)" if act else base
        if str(cur) != want:
            sval(b, bs, '/CustomName', dbus.String(want))

    def refresh():
        lbl = fmt_lbl(st['base'], st['target'], st['enabled'], st['paused'])
        s['/SwitchableOutput/output_1/Name'] = lbl
        s['/SwitchableOutput/output_1/Settings/CustomName'] = lbl
        sync_bms(st['enabled'] == 1 and st['paused'], st['target'])
        return False

    def restore():
        st['seq'] += 1
        set_bms_chg(True)
        cur = gval(b, 'com.victronenergy.settings', '/Settings/SystemSetup/MaxChargeCurrent')
        if is_valid_num(cur) and float(cur) == 0.0:
            sv = float(cfg['saved_curr'])
            sval(
                b,
                'com.victronenergy.settings',
                '/Settings/SystemSetup/MaxChargeCurrent',
                dbus.Double(sv if sv != 0.0 else -1.0),
            )

    def delayed_bms_off(seq_id):
        if st['seq'] == seq_id and st['enabled'] == 1 and st['paused']:
            set_bms_chg(False)
        return False

    def evaluate():
        was = st['paused']
        if st['enabled'] == 0 or st['target'] >= 100:
            st['paused'] = False
            restore()
            refresh() if was else sync_bms(False, st['target'])
            return False

        soc = get_soc(b)
        if soc is None:
            return False

        cur = gval(b, 'com.victronenergy.settings', '/Settings/SystemSetup/MaxChargeCurrent', -1.0)
        mc = float(cur) if is_valid_num(cur) else -1.0

        if not st['paused'] and soc >= float(st['target']):
            st['paused'] = True
            st['seq'] += 1
            if mc != 0.0:
                cfg['saved_curr'] = mc
            sval(b, 'com.victronenergy.settings', '/Settings/SystemSetup/MaxChargeCurrent', dbus.Double(0.0))
            GLib.timeout_add(BMS_DELAY_MS, delayed_bms_off, st['seq'])
            refresh()
        elif st['paused'] and soc <= (float(st['target']) - HYST):
            st['paused'] = False
            restore()
            refresh()
        else:
            if not st['paused']:
                if mc == 0.0:
                    restore()
                set_bms_chg(True)
            elif int(cfg['bms_mosfet']) == 0:
                set_bms_chg(True)
            sync_bms(st['paused'], st['target'])
        return False

    def on_st(p, v):
        try:
            nv = 1 if int(round(float(v))) else 0
            st['enabled'] = nv
            if nv == 0:
                st['paused'] = False
            cfg['enabled'] = nv
            refresh()
            GLib.idle_add(evaluate)
            return True
        except Exception:
            return False

    def on_dim(p, v):
        try:
            nt = max(5, min(100, int(round(float(v)))))
            st['target'] = nt
            soc = get_soc(b)
            if soc is not None and soc < float(nt):
                st['paused'] = False
            cfg['target'] = nt
            refresh()
            GLib.idle_add(evaluate)
            return True
        except Exception:
            return False

    def on_nm(p, v):
        try:
            st['base'] = cln_sw(v)
            cfg['custom_name'] = st['base']
            GLib.idle_add(refresh)
            return True
        except Exception:
            return False

    lbl0 = fmt_lbl(st['base'], st['target'], st['enabled'], st['paused'])
    for k, v in [
        ('/Mgmt/ProcessName', __file__),
        ('/Mgmt/ProcessVersion', '2.1'),
        ('/Mgmt/Connection', 'Virtual SoC Limiter'),
        ('/DeviceInstance', 100),
        ('/ProductId', 0xB030),
        ('/ProductName', 'SoC Ladebegrenzung'),
        ('/FirmwareVersion', '2.10'),
        ('/Connected', 1),
        ('/State', 0x100),
        ('/SwitchableOutput/output_1/Name', lbl0),
        ('/SwitchableOutput/output_1/Type', 2),
        ('/SwitchableOutput/output_1/Status', 0x00),
    ]:
        s.add_path(k, v)

    s.add_path('/CustomName', 'SoC Ladebegrenzung', writeable=True)
    s.add_path('/SwitchableOutput/output_1/State', st['enabled'], writeable=True, onchangecallback=on_st)
    s.add_path('/SwitchableOutput/output_1/Dimming', st['target'], writeable=True, onchangecallback=on_dim)
    for k, v in [('Type', 2), ('ValidTypes', 4), ('Function', 2), ('Group', 'Batterie'), ('ShowUIControl', 3)]:
        s.add_path(f'/SwitchableOutput/output_1/Settings/{k}', v, writeable=True)
    s.add_path('/SwitchableOutput/output_1/Settings/CustomName', lbl0, writeable=True, onchangecallback=on_nm)
    s.register()

    loop = GLib.MainLoop()

    def stop(sig, frm):
        restore()
        sync_bms(False, st['target'])
        loop.quit()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    evaluate()
    GLib.timeout_add(3000, lambda: (evaluate(), True)[1])
    loop.run()


if __name__ == '__main__':
    main()
