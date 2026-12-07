#!/usr/bin/env bash
# Встановлення бота на свіжий сервер Ubuntu. Запуск (від root):
#   curl -fsSL https://raw.githubusercontent.com/vasylnax/crypto-data/main/bot/install.sh | bash
# Ключі вводяться тут, на сервері, і зберігаються лише у /etc/altbot.env (доступ тільки root і службі бота).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Запусти від root (sudo -i)"; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq git python3 ca-certificates >/dev/null
id altbot >/dev/null 2>&1 || useradd -r -m -d /opt/altbot -s /usr/sbin/nologin altbot
if [ ! -d /opt/altbot/repo/.git ]; then
  sudo -u altbot git clone -q --depth 50 https://github.com/vasylnax/crypto-data.git /opt/altbot/repo
fi
mkdir -p /var/lib/altbot && chown altbot:altbot /var/lib/altbot
if [ ! -f /etc/altbot.env ]; then
  echo; echo "=== Налаштування бота ==="
  echo "Режим: dry (без ордерів), testnet (тестова мережа Binance) або live (реальні гроші)."
  read -rp "MODE [dry]: " MODE </dev/tty; MODE=${MODE:-dry}
  read -rp "CAPITAL — максимум сумарних позицій, \$ [200]: " CAPITAL </dev/tty; CAPITAL=${CAPITAL:-200}
  read -rp "EXCLUDE — монети, якими торгуєш руками, через кому (напр. ZEC,INIT,STRK), Enter — немає: " EXCL </dev/tty
  KEY=""; SEC=""
  if [ "$MODE" != "dry" ]; then
    read -rsp "BINANCE API key (не показується): " KEY </dev/tty; echo
    read -rsp "BINANCE API secret (не показується): " SEC </dev/tty; echo
  fi
  read -rsp "Telegram bot token (Enter — пропустити): " TG </dev/tty; echo
  read -rp "Telegram chat id (Enter — пропустити): " CHAT </dev/tty
  umask 077
  cat > /etc/altbot.env <<EOF
MODE=$MODE
CAPITAL=$CAPITAL
MAX_POS=12
LEVERAGE=2
EXCLUDE=$EXCL
BOT_STATE_DIR=/var/lib/altbot
BINANCE_KEY=$KEY
BINANCE_SECRET=$SEC
TG_TOKEN=$TG
TG_CHAT=$CHAT
EOF
  chown root:altbot /etc/altbot.env && chmod 640 /etc/altbot.env
fi
cat > /etc/systemd/system/altbot.service <<'EOF'
[Unit]
Description=altbot (crypto-data)
After=network-online.target
Wants=network-online.target
[Service]
User=altbot
EnvironmentFile=/etc/altbot.env
WorkingDirectory=/opt/altbot/repo/bot
ExecStart=/usr/bin/python3 -u /opt/altbot/repo/bot/bot.py
Restart=always
RestartSec=10
NoNewPrivileges=true
ProtectSystem=full
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload && systemctl enable -q --now altbot
sleep 3
echo; echo "Готово. IP цього сервера (його вкажи в обмеженнях API-ключа на Binance):"
curl -fsS4 https://api.ipify.org || hostname -I
echo; echo "Стан: systemctl status altbot --no-pager | head -5"
echo "Журнал: journalctl -u altbot -n 30 --no-pager"
echo "Змінити налаштування: nano /etc/altbot.env && systemctl restart altbot"
