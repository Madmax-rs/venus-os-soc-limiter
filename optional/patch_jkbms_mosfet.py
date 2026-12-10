#!/usr/bin/env python3
"""
Optional patch for dbus-serialbattery (jkbms.py) to expose /Io/ForceChargingOff
on D-Bus so SoC Limiter can toggle the JK BMS charge MOSFET.
"""
import os
import shutil
import sys

CANDIDATES = [
    '/data/apps/dbus-serialbattery/bms/jkbms.py',
    '/data/etc/dbus-serialbattery/bms/jkbms.py',
    '/opt/victronenergy/dbus-serialbattery/bms/jkbms.py',
]


def find_jkbms():
    for path in CANDIDATES:
        if os.path.isfile(path):
            return path
    return None


def main():
    path = find_jkbms()
    if not path:
        print('jkbms.py not found in standard dbus-serialbattery directories.')
        sys.exit(1)

    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()

    if 'ForceChargingOff' in src or 'force_charging_off' in src:
        print(f'Already patched: {path}')
        return

    backup = path + '.bak'
    if not os.path.exists(backup):
        shutil.copy2(path, backup)
        print(f'Backup created: {backup}')

    target = 'self.control_allow_charge = True'
    patch = (
        'self.control_allow_charge = True\n'
        '        self.has_force_charging_off = True'
    )

    if target not in src:
        print('Expected anchor not found in jkbms.py; please check dbus-serialbattery version.')
        sys.exit(1)

    src = src.replace(target, patch, 1)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(src)

    print(f'Successfully patched {path}. Restart dbus-serialbattery to apply.')


if __name__ == '__main__':
    main()
