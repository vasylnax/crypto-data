# Щоденний розбір агента (робоча пам'ятка для розбору; оновлювати разом із кодом)

Дані: гілка bot-log, `botlog/agent.jsonl` (останні 2000 рядків, бот викладає щогодини). Записи сортування, які до трейдерів не дійшли, лежать лише на сервері (`agent_triage.jsonl`).

Типи записів у журналі:
- `triage` (тільки передані трейдерам): s, kind, event, reason, cost, feat
- `decision`: trader, s, kind, event, action, confidence, stop_pct, tp_pct, max_hold_min, recheck_min, reason, px (ціна в досьє), px_dec (ціна на момент відповіді), feat, cost, tok [вхід, вихід, з кешу], web [пошукові запити]
- `open`: trader, id, s, side, entry (відкриття наступної хвилини), px_seen, px_dec, lag_s (від події до входу)
- `close`: trader, id, s, side, entry, gross_pct, pnl_pct (після витрат і фандингу), fund_pct, why (стоп / тейк / час / рішення агента), mins, kind, confidence
- `cancel`; `stats` (щогодини: ev_fast, ev_liq, ev_mover, ev_signal, ev_news, triaged, escalated, paced, decisions, entries, *_err, spend_day)

Що рахувати щодня:
1. Кожен трейдер окремо: закритих угод, середній pnl_pct, сума, частка плюсових; розріз за видом події (kind) і напрямком.
2. Спільні події: де Fable і Sonnet розійшлись і хто мав рацію (критерій G2).
3. Калібрування: confidence >= 0.6 проти < 0.6 (критерій G3).
4. Ціна: витрати за добу (spend_day), долари й токени на розбір, скільки пошуків; рішення з пошуком проти рішень без нього.
5. Запізнення: lag_s і зсув px_seen → entry (у бік угоди чи проти).
6. Сенсор: подій на годину за видами, частка пройдених через сортування; якщо подій забагато чи замало — пороги AGENT_FAST3, AGENT_FAST10, AGENT_LIQ_USD, AGENT_MIN_QV.
7. Пропущені події (skip): що сталося з ціною далі — чи не пропускає агент добрі угоди систематично.
8. Збої: *_err у stats; за потреби попросити вивід `config.sh agentlog`.

Критерії G1–G4 записано в research/HYPOTHESES.md до першого рішення; змінювати їх не можна.
Змінювати можна: PLAYBOOK.md (кожна правка з датою; результати до і після рахуються окремо), пороги сенсора, бюджет, склад трейдерів.

## Тренажер (повтор на історичних досьє)
Запускає користувач: `bash /opt/altbot/repo/bot/config.sh replay` (набір s1b або collapse, межа витрат). Результат агент сам викладає в гілку bot-log: `botlog/replay_<набір>.jsonl`.
Оцінка: `git fetch origin '+refs/heads/bot-log:refs/remotes/origin/bot-log' && python3 research/replay_api_score.py s1b` (для collapse потрібні хвилинні дані в /tmp, шлях у /tmp/m1dir.txt і /tmp/m5dir.txt; якщо їх немає — розпакувати гілки bt-m1, bt-m5).
Критерії T1–T4 — у research/HYPOTHESES.md. Набір s1b одноразовий: правки підказок після нього перевіряти на новому наборі.
Сліпий повтор «у чаті» 09.12.2026 (16 угод, -0.62% ± 2.61): research/replay/, результат у HYPOTHESES.md.
Перевірка V1 (09.12.2026): набір `s1b_old` — 1516 сигналів v2 до 01.07.2026, без пам'ятки, лише Sonnet (у `config.sh replay` це набір `old`, він іде за замовчуванням). Оцінка: `python3 research/replay_api_score.py s1b_old` — сама друкує вердикт V1. Збирання набору: `python3 research/replay_sets.py old` (потрібні /tmp/trades3y.pkl і годинні дані трьох років).
