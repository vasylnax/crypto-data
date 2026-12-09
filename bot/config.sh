#!/usr/bin/env bash
# Налаштування бота на сервері (від root):  bash /opt/altbot/repo/bot/config.sh <команда>
#   test      — перевірка звʼязку (у режимі live: повний круг ордерів на ~$7)
#   telegram  — підключити сповіщення
#   live      — ввести ключі Binance, перевірити й перемкнути на реальні гроші
#   github    — токен, щоб бот викладав журнал угод у репозиторій (гілка bot-log)
#   dry       — повернути холостий режим
#   log       — останні рядки журналу
#   agent     — ввести ключ Claude API й запустити агента (паперовий режим); agentlog — його журнал; agentstop — зупинити
#   replay    — тренажер: моделі приймають рішення по історичних досьє (набори s1b, collapse), у фоні, з межею витрат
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
  budget)
    CUR=$(grep -E '^(CAPITAL|MAX_POS|LEVERAGE|TRADE_USD)=' "$ENVF" | tr '\n' ' ')
    CL=$(grep -E '^LEVERAGE=' "$ENVF" | cut -d= -f2 || true); CL=${CL:-2}
    echo "Зараз: $CUR"
    read -rp "CAPITAL — максимум сумарних позицій, \$: " CAP </dev/tty
    read -rp "MAX_POS — скільки позицій одночасно: " MP </dev/tty
    read -rp "Плече нових позицій (ізольоване, стоп однаково 8% за ціною) [$CL]: " LV </dev/tty; LV=${LV:-$CL}
    case "$CAP$MP$LV" in ''|*[!0-9]*) echo "Потрібні цілі числа. Нічого не змінено."; exit 1 ;; esac
    if [ "$LV" -lt 1 ] || [ "$LV" -gt 5 ]; then echo "Плече від 1 до 5. Нічого не змінено."; exit 1; fi
    cp "$ENVF" "$ENVF.bak"; chmod 600 "$ENVF.bak"
    setv CAPITAL "$CAP"; setv MAX_POS "$MP"; setv LEVERAGE "$LV"; systemctl restart altbot
    TU=$(grep -E '^TRADE_USD=' "$ENVF" | cut -d= -f2 || true); TU=${TU:-$((CAP / MP))}
    DL=$(grep -E '^DAILY_LOSS=' "$ENVF" | cut -d= -f2 || true); DL=${DL:-$((CAP / 20))}
    echo "Готово: ліміт \$$CAP, до $MP позицій, угода \$$TU, плече нових позицій ${LV}x, денний ліміт втрат \$$DL. Відкриті позиції не змінюються (у них лишається старе плече)."
    echo "Застава на всі позиції: \$$((CAP / LV)) + запас \$$((CAP / 10)) = на ф'ючерсному гаманці субакаунта треба \$$((CAP / LV + CAP / 10)). Якщо менше — зайві заявки біржа відхилить, бот просто пропустить вхід." ;;
  agent)
    CURK=$(grep -E '^CLAUDE_KEY=' "$ENVF" | cut -d= -f2- || true)
    if [ -n "$CURK" ]; then read -rsp "Claude API key: Enter — лишити збережений, або встав новий (не показується): " K </dev/tty; echo; K=${K:-$CURK}
    else read -rsp "Claude API key з platform.claude.com (не показується): " K </dev/tty; echo; fi
    if [ -z "$K" ]; then echo "Порожній ключ. Нічого не змінено."; exit 1; fi
    CURB=$(grep -E '^AGENT_USD_DAY=' "$ENVF" | cut -d= -f2- || true); CURB=${CURB:-8}
    read -rp "Денна межа витрат на Claude API, \$ [$CURB]: " B </dev/tty; B=${B:-$CURB}
    case "$B" in *[!0-9.]*|'') echo "Межа має бути числом. Нічого не змінено."; exit 1 ;; esac
    read -rp "Дорога модель Fable розбирає: 1 — усі події, 2 — лише оголошення біржі, решту бере Sonnet (приблизно вшестеро дешевше) [2]: " O </dev/tty
    case "${O:-2}" in 1) ONLYV="" ;; *) ONLYV="claude-fable-5-2=news" ;; esac
    cp "$ENVF" "$ENVF.bak"; chmod 600 "$ENVF.bak"; setv CLAUDE_KEY "$K"; setv AGENT_USD_DAY "$B"; setv AGENT_ONLY "$ONLYV"
    SKIP=""; if [ "$K" = "$CURK" ] && systemctl is-active -q altagent; then SKIP=1; echo "Ключ той самий, агент уже працює — пробний розбір пропускаю."
    else echo "Перевіряю ключ, моделі й дані, потім пробний розбір однієї монети — усе разом 1–3 хвилини…"; fi
    if [ -n "$SKIP" ] || ( set -a; . "$ENVF"; set +a; cd /opt/altbot/repo/agent; sudo -E -u altbot python3 -u agent.py check ); then
      cat > /etc/systemd/system/altagent.service <<'EOF'
[Unit]
Description=altagent (Claude decision agent, paper mode)
After=network-online.target
Wants=network-online.target
[Service]
User=altbot
EnvironmentFile=/etc/altbot.env
WorkingDirectory=/opt/altbot/repo/agent
ExecStart=/usr/bin/python3 -u /opt/altbot/repo/agent/agent.py
Restart=always
RestartSec=15
NoNewPrivileges=true
ProtectSystem=full
[Install]
WantedBy=multi-user.target
EOF
      systemctl daemon-reload && systemctl enable -q altagent && systemctl restart altagent
      echo; echo "Агент працює в паперовому режимі (межа \$$B на добу): грошей не чіпає, рішення пише в Telegram. Журнал: bash $DIRB/config.sh agentlog"
      BOT_T=$(date -d "$(systemctl show altbot -p ActiveEnterTimestamp --value 2>/dev/null)" +%s 2>/dev/null || echo 0)
      if systemctl is-active -q altbot && [ "$(stat -c %Y "$DIRB/bot.py" 2>/dev/null || echo 0)" -gt "$BOT_T" ]; then
        read -rp "Код бота на диску новіший за запущений (без перезапуску журнал агента не викладається). Перезапустити бота зараз? Позиції й лімітки він підхопить сам. [Y/n]: " R </dev/tty
        case "${R:-y}" in y|Y|т|Т|д|Д) systemctl restart altbot; echo "Бота перезапущено." ;; *) echo "Бота не чіпав. Перезапустити пізніше: systemctl restart altbot" ;; esac
      fi
    else cp "$ENVF.bak" "$ENVF"; echo; echo "ПЕРЕВІРКА НЕ ПРОЙШЛА — налаштування не змінено. Скинь цей текст у чат (ключа в ньому немає)."; exit 1; fi ;;
  replay)
    grep -q '^CLAUDE_KEY=.' "$ENVF" || { echo "Спершу заведи ключ: bash $DIRB/config.sh agent"; exit 1; }
    read -rp "Набір: old (перевірка на 1516 старих сигналах бота, лише Sonnet), s1b (301 сигнал) чи collapse (обвали, 278) [old]: " S </dev/tty; S=${S:-old}
    case "$S" in old) S=s1b_old ;; s1b|collapse) ;; *) echo "Невідомий набір. Нічого не запущено."; exit 1 ;; esac
    if [ "$S" = s1b_old ]; then MODS=claude-sonnet-5-5; DEF=25
    else
      MODS=$(grep -E '^AGENT_MODELS=' "$ENVF" | cut -d= -f2- || true); MODS=${MODS:-claude-fable-5-2,claude-sonnet-5-5}; DEF=25
      read -rp "Додати до порівняння Opus 5.5 (ще приблизно \$9)? [y/N]: " O </dev/tty
      case "$O" in y|Y|т|Т|д|Д) case "$MODS" in *opus*) ;; *) MODS="$MODS,claude-opus-5-5" ;; esac; DEF=35 ;; esac
    fi
    read -rp "Межа витрат на цей прогін, \$ [$DEF]: " B </dev/tty; B=${B:-$DEF}
    case "$B" in *[!0-9.]*|'') echo "Межа має бути числом. Нічого не запущено."; exit 1 ;; esac
    if systemctl is-active -q altreplay; then echo "Попередній прогін ще триває. Стежити: journalctl -u altreplay -f   Зупинити: systemctl stop altreplay"; exit 1; fi
    systemctl reset-failed altreplay 2>/dev/null || true
    systemd-run -q --unit=altreplay --uid=altbot --working-directory=/opt/altbot/repo/agent -p EnvironmentFile="$ENVF" --setenv=AGENT_REPLAY_USD="$B" --setenv=AGENT_REPLAY_MODELS="$MODS" \
      /usr/bin/python3 -u /opt/altbot/repo/agent/agent.py replay "$S"
    echo "Тренажер запущено у фоні: набір $S, моделі $MODS, межа \$$B, до 1.5 години. Грошей на біржі не чіпає. Підсумок прийде в Telegram."
    echo "Стежити: journalctl -u altreplay -f   Зупинити: systemctl stop altreplay   Продовжити пізніше: та сама команда." ;;
  agentlog) journalctl -u altagent -n 60 --no-pager ;;
  agentstop) systemctl disable -q --now altagent; echo "Агента зупинено." ;;
  github)
    read -rsp "GitHub token (не показується): " G </dev/tty; echo
    R=$(curl -s -m 15 -H "Authorization: Bearer $G" -H "User-Agent: altbot" https://api.github.com/repos/vasylnax/crypto-data || true)
    if echo "$R" | grep -q '"push": *true'; then setv GH_TOKEN "$G"; systemctl restart altbot; echo "Готово: токен працює, бот перезапущено. Журнал зʼявиться після найближчого скану."
    else echo "Токен не дає запису в crypto-data. Перевір: Repository access = crypto-data, Contents = Read and write."; exit 1; fi ;;
  dry) setv MODE dry; systemctl restart altbot; echo "Холостий режим." ;;
  *) echo "Команди: test | telegram | github | live | budget | agent | replay | agentlog | agentstop | dry | log" ;;
esac
