#!/usr/bin/env bash
# Налаштування бота на сервері (від root):  bash /opt/altbot/repo/bot/config.sh <команда>
#   test      — перевірка звʼязку (у режимі live: повний круг ордерів на ~$7)
#   telegram  — підключити сповіщення
#   live      — ввести ключі Binance, перевірити й перемкнути на реальні гроші
#   dry       — повернути холостий режим
#   log       — останні рядки журналу
set -euo pipefail
ENVF=/etc/altbot.env; DIRB=/opt/altbot/repo/bot
setv() { if grep -q "^$1=" "$ENVF"; then sed -i "s|^$1=.*|$1=$2|" "$ENVF"; else echo "$1=$2" >> "$ENVF"; fi; }
runtest() { ( set -a; . "$ENVF"; set +a; cd "$DIRB"; sudo -E -u altbot python3 -u bot.py selftest ); }
case "${1:-}" in
  test) runtest ;;
  log) journalctl -u altbot -n 40 --no-pager ;;
  telegram)
    read -rsp "Telegram bot token (не показується): " T </dev/tty; echo
    read -rp "Telegram chat id: " C </dev/tty
    R=$(curl -s -m 10 "https://api.telegram.org/bot$T/sendMessage" --data-urlencode "chat_id=$C" --data-urlencode "text=altbot: звʼязок є" || true)
    if echo "$R" | grep -q '"ok":true'; then setv TG_TOKEN "$T"; setv TG_CHAT "$C"; systemctl restart altbot; echo "Готово: повідомлення надіслано, бот перезапущено."
    else echo "Не вийшло. Перевір токен і chat id, і що ти натиснув Start у своєму боті. Відповідь Telegram: $(echo "$R" | head -c 200)"; exit 1; fi ;;
  live)
    read -rsp "BINANCE API key (не показується): " K </dev/tty; echo
    read -rsp "BINANCE API secret (не показується): " S </dev/tty; echo
    read -rp "CAPITAL — максимум сумарних позицій, \$ [100]: " CAP </dev/tty; CAP=${CAP:-100}
    read -rp "MAX_POS — скільки позицій одночасно [10]: " MP </dev/tty; MP=${MP:-10}
    cp "$ENVF" "$ENVF.bak"; chmod 600 "$ENVF.bak"
    setv BINANCE_KEY "$K"; setv BINANCE_SECRET "$S"; setv CAPITAL "$CAP"; setv MAX_POS "$MP"; setv MODE live
    systemctl stop altbot
    if runtest; then systemctl start altbot; echo; echo "Бот працює на реальних грошах: ліміт \$$CAP, до $MP позицій."
    else cp "$ENVF.bak" "$ENVF"; systemctl start altbot; echo; echo "ПЕРЕВІРКА НЕ ПРОЙШЛА — бот повернуто в попередній режим. Скинь цей текст у чат."; exit 1; fi ;;
  dry) setv MODE dry; systemctl restart altbot; echo "Холостий режим." ;;
  *) echo "Команди: test | telegram | live | dry | log" ;;
esac
