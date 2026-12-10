#!/bin/bash
SCRIPT_PATH="/data/soc_limiter.py"
RC_LOCAL="/data/rc.local"
LOG_PATH="/var/log/soc_limiter.log"

if [ "$1" = "--uninstall" ]; then
    echo "Entferne SoC Ladebegrenzung..."
    pkill -f "[s]oc_limiter.py" 2>/dev/null
    if [ -f "$RC_LOCAL" ]; then
        sed -i '/soc_limiter\.py/d' "$RC_LOCAL"
    fi
    rm -f "$SCRIPT_PATH" "$LOG_PATH"
    echo "Deinstallation abgeschlossen."
    exit 0
fi

if [ ! -f "$SCRIPT_PATH" ]; then
    echo "Fehler: $SCRIPT_PATH wurde nicht gefunden."
    exit 1
fi

chmod +x "$SCRIPT_PATH"

if [ ! -f "$RC_LOCAL" ]; then
    printf '#!/bin/bash\n' > "$RC_LOCAL"
fi
chmod +x "$RC_LOCAL"

if ! grep -q "soc_limiter.py" "$RC_LOCAL"; then
    printf 'nohup python3 /data/soc_limiter.py >/var/log/soc_limiter.log 2>&1 &\n' >> "$RC_LOCAL"
fi

pkill -f "[s]oc_limiter.py" 2>/dev/null
nohup python3 "$SCRIPT_PATH" >"$LOG_PATH" 2>&1 &
sleep 2

if pgrep -af "soc_limiter.py" >/dev/null; then
    echo "SoC Ladebegrenzung erfolgreich installiert und gestartet."
else
    echo "Start fehlgeschlagen. Log-Ausgabe:"
    cat "$LOG_PATH"
    exit 1
fi
