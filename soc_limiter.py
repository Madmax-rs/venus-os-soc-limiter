#!/usr/bin/env python3
import os, sys, re, math, time, signal, dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

DBusGMainLoop(set_as_default=True)
sys.path.insert(1, '/opt/victronenergy/dbus-systemcalc-py/ext/velib_python')
from vedbus import VeDbusService
from settingsdevice import SettingsDevice

HYST = 2.0
BMS_DELAY_MS = 5000
MIN_VALID_TS = 1700000000
TAIL_CURR_MAX = 2.0
FULL_HOLD_SEC = 30

DEF_SW = {'de': 'Ladelimit', 'en': 'Charge Limit'}
DEF_BL = {'de': 'SoC BatteryLife', 'en': 'SoC BatteryLife'}
DEF_NT = {'de': 'Kalibrierungs-Benachrichtigung', 'en': 'Calibration Notification'}
DEF_DAYS = {'de': 'Kalibrierungs-Intervall', 'en': 'Calibration Interval'}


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


def is_num(v):
    return v is not None and not isinstance(v, (list, tuple, dict, str, bytes))


def get_lang(b):
    v = gval(b, 'com.victronenergy.settings', '/Settings/Gui/Language')
    if not v:
        v = os.environ.get('LANG', 'en')
    return 'de' if str(v).strip().lower().startswith('de') else 'en'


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
    if is_num(v):
        return float(v)
    bs = bat_srv(b)
    v = gval(b, bs, '/Soc') if bs else None
    return float(v) if is_num(v) else None


def get_curr(b):
    v = gval(b, 'com.victronenergy.system', '/Dc/Battery/Current')
    if is_num(v):
        return float(v)
    bs = bat_srv(b)
    v = gval(b, bs, '/Dc/0/Current') if bs else None
    return float(v) if is_num(v) else None


def get_volt(b):
    v = gval(b, 'com.victronenergy.system', '/Dc/Battery/Voltage')
    if is_num(v):
        return float(v)
    bs = bat_srv(b)
    v = gval(b, bs, '/Dc/0/Voltage') if bs else None
    return float(v) if is_num(v) else None


def get_full_v(b, cfg_v, volt):
    if cfg_v > 0.0:
        return cfg_v
    bs = bat_srv(b)
    mcv = gval(b, bs, '/Info/MaxChargeVoltage') if bs else None
    if is_num(mcv) and float(mcv) > 10.0:
        return float(mcv) - 0.2
    if volt is not None:
        if volt > 40.0:
            return 54.8
        if volt > 20.0:
            return 27.4
    return 13.7


def cln_sw(r, lang='de'):
    s = re.sub(
        r'\s*·\s*(0\s*A|Aktiv|Active|Bereit|Ready|Aus|Off|Ignoriert bis [^·]+|Ignored until [^·]+)\s*$',
        '',
        str(r or ''),
        flags=re.I,
    )
    s = re.sub(r'\s*\(\d+\s*%\)\s*$', '', s).strip()
    if not s or s.lower() in ('ladelimit', 'ladebegrenzung', 'charge limit'):
        return DEF_SW[lang]
    return s


def cln_bl(r, lang='de'):
    s = re.sub(
        r'\s*·\s*(Aus|Off|noch\s+\d+\s*T|\d+\s*d\s*left|100%-Zyklus läuft|100%\s*cycle\s*active|100%\s*fällig|100%\s*due)\s*$',
        '',
        str(r or ''),
        flags=re.I,
    ).strip()
    if not s or s.lower() in ('soc batterylife', 'batterylife'):
        return DEF_BL[lang]
    return s


def cln_nt(r, lang='de'):
    s = str(r or '').strip()
    if not s or s.lower() in (
        'kalibrierungs-benachrichtigung',
        'kalibrierungs-hinweis',
        'kalibierungs-hinweis',
        'calibration notification',
    ):
        return DEF_NT[lang]
    return s


def cln_days(r, lang='de'):
    s = re.sub(r'\s*\(\d+\s*(?:Tage?|days?)\)\s*$', '', str(r or ''), flags=re.I).strip()
    if not s or s.lower() in ('kalibrierungs-intervall', 'calibration interval'):
        return DEF_DAYS[lang]
    return s


def cln_bms(r):
    return re.sub(r'\s*·\s*Limit (?:aktiv|active)\s*\(\d+\s*%\)\s*$', '', str(r or '')).strip()


def fmt_lbl(base, tgt, en, paused, bl_ovr, lang='de'):
    if not en:
        st = 'Aus' if lang == 'de' else 'Off'
    elif bl_ovr:
        st = 'Ignoriert bis SOC-Reset Zyklus' if lang == 'de' else 'Ignored until SOC-Reset cycle'
    elif paused:
        st = 'Aktiv' if lang == 'de' else 'Active'
    else:
        st = 'Bereit' if lang == 'de' else 'Ready'
    return f"{base} ({tgt} %) · {st}"


def fmt_bl(base, en, due, rem, ovr, lang='de'):
    if not en:
        st = 'Aus' if lang == 'de' else 'Off'
    elif ovr:
        st = '100%-Zyklus läuft' if lang == 'de' else '100% cycle active'
    elif due:
        st = '100% fällig' if lang == 'de' else '100% due'
    else:
        st = f"noch {rem} T" if lang == 'de' else f"{rem} d left"
    return f"{base} · {st}"


def fmt_days(base, days, lang='de'):
    if lang == 'de':
        return f"{base} ({days} Tage)" if days != 1 else f"{base} (1 Tag)"
    return f"{base} ({days} days)" if days != 1 else f"{base} (1 day)"


def main():
    b = dbus.SystemBus()
    for _ in range(15):
        if not b.name_has_owner('com.victronenergy.switch.soc_limiter'):
            break
        time.sleep(0.2)
    else:
        sys.exit(0)

    lang0 = get_lang(b)
    cfg = SettingsDevice(
        bus=b,
        supportedSettings={
            'enabled': ['/Settings/SoCLimiter/Enabled', 1, 0, 1],
            'target': ['/Settings/SoCLimiter/TargetSoc', 80, 5, 100],
            'saved_curr': ['/Settings/SoCLimiter/SavedMaxCurrent', -1.0, -1.0, 1000.0],
            'custom_name': ['/Settings/SoCLimiter/CustomName', DEF_SW[lang0], 0, 0],
            'bms_name': ['/Settings/SoCLimiter/BmsBaseName', '', 0, 0],
            'bms_blocked': ['/Settings/SoCLimiter/BmsBlocked', 0, 0, 1],
            'bms_mosfet': ['/Settings/SoCLimiter/EnableBmsMosfet', 1, 0, 1],
            'bl_enabled': ['/Settings/SoCLimiter/BatteryLifeEnabled', 1, 0, 1],
            'bl_name': ['/Settings/SoCLimiter/BatteryLifeName', DEF_BL[lang0], 0, 0],
            'cal_days': ['/Settings/SoCLimiter/CalibrationDays', 14, 1, 90],
            'days_name': ['/Settings/SoCLimiter/CalibrationDaysName', DEF_DAYS[lang0], 0, 0],
            'last_full_ts': ['/Settings/SoCLimiter/LastFullChargeTs', 0, 0, 2147483647],
            'cal_due': ['/Settings/SoCLimiter/CalibrationDue', 0, 0, 1],
            'full_volt': ['/Settings/SoCLimiter/FullVoltage', 0.0, 0.0, 100.0],
            'notify_cal': ['/Settings/SoCLimiter/NotifyCalibration', 1, 0, 1],
            'cal_notified': ['/Settings/SoCLimiter/CalibrationNotified', 0, 0, 1],
            'notify_name': ['/Settings/SoCLimiter/NotifyName', DEF_NT[lang0], 0, 0],
            'nt_ui': ['/Settings/SoCLimiter/NotifyShowUI', 0, 0, 3],
            'days_ui': ['/Settings/SoCLimiter/DaysShowUI', 0, 0, 3],
        },
        eventCallback=None,
    )

    st = {
        'enabled': 1 if int(cfg['enabled']) else 0,
        'target': max(5, min(100, int(cfg['target']))),
        'base': cln_sw(cfg['custom_name'], lang0),
        'bl_enabled': 1 if int(cfg['bl_enabled']) else 0,
        'bl_base': cln_bl(cfg['bl_name'], lang0),
        'nt_base': cln_nt(cfg['notify_name'], lang0),
        'days_base': cln_days(cfg['days_name'], lang0),
        'paused': False,
        'bl_ovr': False,
        'due': int(cfg['cal_due']) == 1,
        'rem': max(1, int(cfg['cal_days'])),
        'seq': 0,
        'full_since': 0,
    }
    s = VeDbusService('com.victronenergy.switch.soc_limiter', register=False)

    def set_bms_chg(allow):
        bs = bat_srv(b)
        if not bs:
            return
        cur = gval(b, bs, '/Io/ForceChargingOff')
        if not is_num(cur):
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

    def sync_bms(act, tgt, lang):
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
        tag = f"Limit {'aktiv' if lang == 'de' else 'active'} ({tgt} %)"
        want = f"{base} · {tag}" if act else base
        if str(cur) != want:
            sval(b, bs, '/CustomName', dbus.String(want))

    def refresh(lang=None):
        if lang is None:
            lang = get_lang(b)
        ch_pfx = 'Ausgang' if lang == 'de' else 'Output'
        for idx in range(1, 5):
            ch_nm = f"{ch_pfx} {idx}"
            if s[f'/SwitchableOutput/output_{idx}/Name'] != ch_nm:
                s[f'/SwitchableOutput/output_{idx}/Name'] = ch_nm

        grp_bat = 'Batterie' if lang == 'de' else 'Battery'
        for idx in (1, 2):
            cg = str(s[f'/SwitchableOutput/output_{idx}/Settings/Group'])
            if cg in ('Batterie', 'Battery') and cg != grp_bat:
                s[f'/SwitchableOutput/output_{idx}/Settings/Group'] = grp_bat

        grp_set = 'Einstellungen' if lang == 'de' else 'Settings'
        for idx in (3, 4):
            cg = str(s[f'/SwitchableOutput/output_{idx}/Settings/Group'])
            if cg in ('Einstellungen', 'Settings') and cg != grp_set:
                s[f'/SwitchableOutput/output_{idx}/Settings/Group'] = grp_set

        lbl1 = fmt_lbl(cln_sw(st['base'], lang), st['target'], st['enabled'], st['paused'], st['bl_ovr'], lang)
        if s['/SwitchableOutput/output_1/Settings/CustomName'] != lbl1:
            s['/SwitchableOutput/output_1/Settings/CustomName'] = lbl1

        lbl2 = fmt_bl(cln_bl(st['bl_base'], lang), st['bl_enabled'], st['due'], st['rem'], st['bl_ovr'], lang)
        if s['/SwitchableOutput/output_2/Settings/CustomName'] != lbl2:
            s['/SwitchableOutput/output_2/Settings/CustomName'] = lbl2

        lbl3 = cln_nt(st['nt_base'], lang)
        if s['/SwitchableOutput/output_3/Settings/CustomName'] != lbl3:
            s['/SwitchableOutput/output_3/Settings/CustomName'] = lbl3
        nt_en = 1 if int(cfg['notify_cal']) else 0
        if s['/SwitchableOutput/output_3/State'] != nt_en:
            s['/SwitchableOutput/output_3/State'] = nt_en

        days = max(1, min(90, int(cfg['cal_days'])))
        lbl4 = fmt_days(cln_days(st['days_base'], lang), days, lang)
        if s['/SwitchableOutput/output_4/Settings/CustomName'] != lbl4:
            s['/SwitchableOutput/output_4/Settings/CustomName'] = lbl4
        if s['/SwitchableOutput/output_4/Dimming'] != days:
            s['/SwitchableOutput/output_4/Dimming'] = days

        sync_bms(st['enabled'] == 1 and st['paused'], st['target'], lang)
        return False

    def restore():
        st['seq'] += 1
        set_bms_chg(True)
        cur = gval(b, 'com.victronenergy.settings', '/Settings/SystemSetup/MaxChargeCurrent')
        if is_num(cur) and float(cur) == 0.0:
            sv = float(cfg['saved_curr'])
            sval(
                b,
                'com.victronenergy.settings',
                '/Settings/SystemSetup/MaxChargeCurrent',
                dbus.Double(sv if sv != 0.0 else -1.0),
            )

    def delayed_bms_off(seq_id):
        if st['seq'] == seq_id and st['enabled'] == 1 and st['paused'] and not st['bl_ovr']:
            set_bms_chg(False)
        return False

    def update_cal(soc, curr, volt, lang):
        now = int(time.time())
        days = max(1, min(90, int(cfg['cal_days'])))
        iv = days * 86400
        if now >= MIN_VALID_TS:
            if int(cfg['last_full_ts']) == 0:
                cfg['last_full_ts'] = now
            v_thr = get_full_v(b, float(cfg['full_volt']), volt)
            soc_ok = soc is not None and soc >= 99.5
            volt_ok = volt is not None and volt >= v_thr
            curr_ok = (curr is None) or (0.0 <= curr <= TAIL_CURR_MAX)
            if soc_ok and volt_ok and curr_ok:
                if st['full_since'] == 0:
                    st['full_since'] = now
                elif (now - st['full_since']) >= FULL_HOLD_SEC:
                    cfg['last_full_ts'] = now
                    if int(cfg['cal_due']) != 0:
                        cfg['cal_due'] = 0
            else:
                st['full_since'] = 0
            if int(cfg['cal_due']) == 0 and (now - int(cfg['last_full_ts'])) >= iv:
                cfg['cal_due'] = 1

        due = int(cfg['cal_due']) == 1
        if not due:
            if int(cfg['cal_notified']) != 0:
                cfg['cal_notified'] = 0
        elif int(cfg['notify_cal']) == 1 and int(cfg['cal_notified']) == 0:
            msg = (
                '100%-Ladung zur SoC-Kalibrierung fällig'
                if lang == 'de'
                else '100% charge required for SoC calibration'
            )
            if sval(b, 'com.victronenergy.platform', '/Notifications/Inject', dbus.String(f'2\tSoC Limiter\t{msg}')):
                cfg['cal_notified'] = 1

        el = max(0, now - int(cfg['last_full_ts'])) if now >= MIN_VALID_TS else 0
        st['due'] = due
        st['rem'] = 0 if due else max(1, min(days, int(math.ceil((iv - el) / 86400.0))))

    def evaluate():
        lang = get_lang(b)
        soc = get_soc(b)
        curr = get_curr(b)
        volt = get_volt(b)
        update_cal(soc, curr, volt, lang)
        st['bl_ovr'] = st['enabled'] == 1 and st['target'] < 100 and st['bl_enabled'] == 1 and st['due']
        if st['enabled'] == 0 or st['target'] >= 100 or st['bl_ovr']:
            st['paused'] = False
            restore()
            refresh(lang)
            return False
        if soc is None:
            refresh(lang)
            return False

        cur = gval(b, 'com.victronenergy.settings', '/Settings/SystemSetup/MaxChargeCurrent', -1.0)
        mc = float(cur) if is_num(cur) else -1.0
        if not st['paused'] and soc >= float(st['target']):
            st['paused'] = True
            st['seq'] += 1
            if mc != 0.0:
                cfg['saved_curr'] = mc
            sval(b, 'com.victronenergy.settings', '/Settings/SystemSetup/MaxChargeCurrent', dbus.Double(0.0))
            GLib.timeout_add(BMS_DELAY_MS, delayed_bms_off, st['seq'])
        elif st['paused'] and soc <= (float(st['target']) - HYST):
            st['paused'] = False
            restore()
        else:
            if not st['paused']:
                if mc == 0.0:
                    restore()
                set_bms_chg(True)
            elif int(cfg['bms_mosfet']) == 0:
                set_bms_chg(True)
        refresh(lang)
        return False

    def on_st(p, v):
        try:
            nv = 1 if int(round(float(v))) else 0
            st['enabled'] = nv
            if nv == 0:
                st['paused'] = False
            cfg['enabled'] = nv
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
            GLib.idle_add(evaluate)
            return True
        except Exception:
            return False

    def on_nm(p, v):
        try:
            lang = get_lang(b)
            st['base'] = cln_sw(v, lang)
            cfg['custom_name'] = st['base']
            GLib.idle_add(refresh, lang)
            return True
        except Exception:
            return False

    def on_bl_st(p, v):
        try:
            nv = 1 if int(round(float(v))) else 0
            st['bl_enabled'] = nv
            cfg['bl_enabled'] = nv
            GLib.idle_add(evaluate)
            return True
        except Exception:
            return False

    def on_bl_nm(p, v):
        try:
            lang = get_lang(b)
            st['bl_base'] = cln_bl(v, lang)
            cfg['bl_name'] = st['bl_base']
            GLib.idle_add(refresh, lang)
            return True
        except Exception:
            return False

    def on_nt_st(p, v):
        try:
            nv = 1 if int(round(float(v))) else 0
            cfg['notify_cal'] = nv
            GLib.idle_add(evaluate)
            return True
        except Exception:
            return False

    def on_nt_nm(p, v):
        try:
            lang = get_lang(b)
            st['nt_base'] = cln_nt(v, lang)
            cfg['notify_name'] = st['nt_base']
            GLib.idle_add(refresh, lang)
            return True
        except Exception:
            return False

    def on_nt_ui(p, v):
        try:
            cfg['nt_ui'] = int(v)
            return True
        except Exception:
            return False

    def on_days_st(p, v):
        try:
            if int(round(float(v))) != 1:
                GLib.idle_add(lambda: (s.__setitem__('/SwitchableOutput/output_4/State', 1), False)[1])
            return True
        except Exception:
            return False

    def on_days_dim(p, v):
        try:
            nd = max(1, min(90, int(round(float(v)))))
            cfg['cal_days'] = nd
            GLib.idle_add(evaluate)
            return True
        except Exception:
            return False

    def on_days_nm(p, v):
        try:
            lang = get_lang(b)
            st['days_base'] = cln_days(v, lang)
            cfg['days_name'] = st['days_base']
            GLib.idle_add(refresh, lang)
            return True
        except Exception:
            return False

    def on_days_ui(p, v):
        try:
            cfg['days_ui'] = int(v)
            return True
        except Exception:
            return False

    days0 = max(1, min(90, int(cfg['cal_days'])))
    ch_pfx0 = 'Ausgang' if lang0 == 'de' else 'Output'
    grp_bat0 = 'Batterie' if lang0 == 'de' else 'Battery'
    grp_set0 = 'Einstellungen' if lang0 == 'de' else 'Settings'
    lbl1 = fmt_lbl(cln_sw(st['base'], lang0), st['target'], st['enabled'], st['paused'], st['bl_ovr'], lang0)
    lbl2 = fmt_bl(cln_bl(st['bl_base'], lang0), st['bl_enabled'], st['due'], st['rem'], st['bl_ovr'], lang0)
    lbl3 = cln_nt(st['nt_base'], lang0)
    lbl4 = fmt_days(cln_days(st['days_base'], lang0), days0, lang0)

    for k, v in [
        ('/Mgmt/ProcessName', __file__),
        ('/Mgmt/ProcessVersion', '2.12'),
        ('/Mgmt/Connection', 'Virtual SoC Limiter'),
        ('/DeviceInstance', 100),
        ('/ProductId', 0xB030),
        ('/ProductName', 'SoC Limiter'),
        ('/FirmwareVersion', '2.12'),
        ('/Connected', 1),
        ('/State', 0x100),
        ('/SwitchableOutput/output_1/Name', f'{ch_pfx0} 1'),
        ('/SwitchableOutput/output_1/Type', 2),
        ('/SwitchableOutput/output_1/Status', 0x00),
        ('/SwitchableOutput/output_2/Name', f'{ch_pfx0} 2'),
        ('/SwitchableOutput/output_2/Type', 1),
        ('/SwitchableOutput/output_2/Status', 0x00),
        ('/SwitchableOutput/output_3/Name', f'{ch_pfx0} 3'),
        ('/SwitchableOutput/output_3/Type', 1),
        ('/SwitchableOutput/output_3/Status', 0x00),
        ('/SwitchableOutput/output_4/Name', f'{ch_pfx0} 4'),
        ('/SwitchableOutput/output_4/Type', 2),
        ('/SwitchableOutput/output_4/Status', 0x00),
    ]:
        s.add_path(k, v)

    s.add_path('/CustomName', 'SoC Limiter', writeable=True)

    s.add_path('/SwitchableOutput/output_1/State', st['enabled'], writeable=True, onchangecallback=on_st)
    s.add_path('/SwitchableOutput/output_1/Dimming', st['target'], writeable=True, onchangecallback=on_dim)
    for k, v in [('Type', 2), ('ValidTypes', 4), ('Function', 2), ('Group', grp_bat0), ('ShowUIControl', 3)]:
        s.add_path(f'/SwitchableOutput/output_1/Settings/{k}', v, writeable=True)
    s.add_path('/SwitchableOutput/output_1/Settings/CustomName', lbl1, writeable=True, onchangecallback=on_nm)

    s.add_path('/SwitchableOutput/output_2/State', st['bl_enabled'], writeable=True, onchangecallback=on_bl_st)
    for k, v in [('Type', 1), ('ValidTypes', 2), ('Function', 2), ('Group', grp_bat0), ('ShowUIControl', 3)]:
        s.add_path(f'/SwitchableOutput/output_2/Settings/{k}', v, writeable=True)
    s.add_path('/SwitchableOutput/output_2/Settings/CustomName', lbl2, writeable=True, onchangecallback=on_bl_nm)

    s.add_path('/SwitchableOutput/output_3/State', 1 if int(cfg['notify_cal']) else 0, writeable=True, onchangecallback=on_nt_st)
    for k, v in [('Type', 1), ('ValidTypes', 2), ('Function', 2), ('Group', grp_set0)]:
        s.add_path(f'/SwitchableOutput/output_3/Settings/{k}', v, writeable=True)
    s.add_path('/SwitchableOutput/output_3/Settings/ShowUIControl', int(cfg['nt_ui']), writeable=True, onchangecallback=on_nt_ui)
    s.add_path('/SwitchableOutput/output_3/Settings/CustomName', lbl3, writeable=True, onchangecallback=on_nt_nm)

    s.add_path('/SwitchableOutput/output_4/State', 1, writeable=True, onchangecallback=on_days_st)
    s.add_path('/SwitchableOutput/output_4/Dimming', days0, writeable=True, onchangecallback=on_days_dim)
    for k, v in [('Type', 2), ('ValidTypes', 4), ('Function', 2), ('Group', grp_set0)]:
        s.add_path(f'/SwitchableOutput/output_4/Settings/{k}', v, writeable=True)
    s.add_path('/SwitchableOutput/output_4/Settings/ShowUIControl', int(cfg['days_ui']), writeable=True, onchangecallback=on_days_ui)
    s.add_path('/SwitchableOutput/output_4/Settings/CustomName', lbl4, writeable=True, onchangecallback=on_days_nm)

    s.register()

    loop = GLib.MainLoop()

    def stop(sig, frm):
        restore()
        sync_bms(False, st['target'], get_lang(b))
        loop.quit()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    evaluate()
    GLib.timeout_add(3000, lambda: (evaluate(), True)[1])
    loop.run()


if __name__ == '__main__':
    main()
