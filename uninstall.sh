#!/bin/bash
set -e

pkill -f "[s]oc_limiter.py" 2>/dev/null || true
sleep 1

if [ -f /data/rc.local ]; then
    sed -i '/# Start Virtual SoC Limiter/d' /data/rc.local
    sed -i '/soc_limiter.py/d' /data/rc.local
fi

rm -f /data/soc_limiter.py /var/log/soc_limiter.log

CUR=$(dbus -y com.victronenergy.settings /Settings/SystemSetup/MaxChargeCurrent GetValue 2>/dev/null | awk -F'= ' '{print $2}')
if [ "${CUR}" = "0" ] || [ "${CUR}" = "0.0" ]; then
    dbus -y com.victronenergy.settings /Settings/SystemSetup/MaxChargeCurrent SetValue -- -1.0 >/dev/null 2>&1 || true
fi

echo "SoC Limiter uninstalled."
