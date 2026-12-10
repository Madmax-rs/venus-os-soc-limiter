#!/bin/bash
set -e

REPO_RAW="https://raw.githubusercontent.com/Madmax-rs/venus-os-soc-limiter/main"
SCRIPT_PATH="/data/soc_limiter.py"
RC_LOCAL="/data/rc.local"

echo "Downloading soc_limiter.py..."
wget -qO "${SCRIPT_PATH}.tmp" "${REPO_RAW}/soc_limiter.py"
mv "${SCRIPT_PATH}.tmp" "${SCRIPT_PATH}"
chmod +x "${SCRIPT_PATH}"

if [ ! -f "${RC_LOCAL}" ]; then
    printf '#!/bin/bash\n' > "${RC_LOCAL}"
fi
chmod +x "${RC_LOCAL}"

if ! grep -q "soc_limiter.py" "${RC_LOCAL}"; then
    printf '\n# Start Virtual SoC Limiter\npython3 /data/soc_limiter.py >/var/log/soc_limiter.log 2>&1 &\n' >> "${RC_LOCAL}"
fi

pkill -f "[s]oc_limiter.py" 2>/dev/null || true
sleep 1
nohup python3 "${SCRIPT_PATH}" >/var/log/soc_limiter.log 2>&1 &
sleep 1

echo "SoC Limiter installed and running."
