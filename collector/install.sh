#!/usr/bin/env bash
# Записувач ринку (стакан + ліквідації). Запуск від root:  bash /opt/altbot/repo/collector/install.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Запусти від root"; exit 1; }
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-websockets >/dev/null 2>&1 || echo "Увага: python3-websockets не встановився — ліквідації не писатимуться."
mkdir -p /var/lib/altbot/data && chown -R altbot:altbot /var/lib/altbot
cat > /etc/systemd/system/altcollector.service <<'EOF'
[Unit]
Description=altcollector (order book + liquidations)
After=network-online.target
Wants=network-online.target
[Service]
User=altbot
EnvironmentFile=/etc/altbot.env
ExecStart=/usr/bin/python3 -u /opt/altbot/repo/collector/collector.py
Restart=always
RestartSec=15
Nice=10
MemoryMax=180M
NoNewPrivileges=true
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload && systemctl enable -q altcollector && systemctl restart altcollector
sleep 6
echo "Записувач запущено. Журнал:"; journalctl -u altcollector -n 8 --no-pager
echo; echo "Перевірити пізніше: journalctl -u altcollector -n 20 --no-pager ; ls -la /var/lib/altbot/data"
