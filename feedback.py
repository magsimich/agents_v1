"""Обратная связь из Telegram: кнопки под сообщениями и обработка нажатий и команд.

Кнопки под отчётом: 👍 интересно, 👎 не то, 🚀 беру в работу. Под сводкой по отсеянным идеям: «стоило разобрать»
(так видно, где фильтр ошибся и отрезал хорошее). Принимаются ТОЛЬКО события из вашего чата.
"""
import logging
import re

import metrics

log = logging.getLogger(__name__)

VALUES = {
    "up": "👍 Интересно",
    "down": "👎 Не то",
    "work": "🚀 Беру в работу",
    "miss": "✅ Стоило разобрать",
}
THANKS = {"up": "Записал: интересно", "down": "Записал: не то", "work": "Записал: беру в работу",
          "miss": "Записал: фильтр отрезал зря"}
_CALLBACK = re.compile(r"^fb:(\d{1,9}):(up|down|work|miss)$")
CHECK = "✅ "


def report_buttons(idea_id: int) -> list:
    """Под отчётом: одна строка из трёх кнопок. Строки: [(текст, callback_data)]."""
    return [[(VALUES[v], f"fb:{idea_id}:{v}") for v in ("up", "down", "work")]]


def skipped_buttons(idea_id: int) -> list:
    return [[(VALUES["miss"], f"fb:{idea_id}:miss")]]


def digest_buttons(rows) -> list:
    return [[(f"✅ №{n}: стоило разобрать", f"fb:{row['id']}:miss")] for n, row in enumerate(rows, start=1)]


def parse_callback(data):
    m = _CALLBACK.match(data or "")
    return (int(m.group(1)), m.group(2)) if m else None


def mark_choice(keyboard, data: str) -> list:
    """Копия клавиатуры, где выбранная кнопка отмечена галочкой (предыдущая отметка снимается)."""
    out = []
    for row in keyboard or []:
        new_row = []
        for button in row:
            text = button.get("text", "")
            if text.startswith(CHECK):
                text = text[len(CHECK):]
            if button.get("callback_data") == data:
                text = CHECK + text
            new_row.append({"text": text, "callback_data": button.get("callback_data")})
        out.append(new_row)
    return out


HELP = ("Команды:\n/stats - качество воронки: точность по источникам и порогам\n/help - эта справка\n\n"
        "Под отчётами нажимайте 👍 / 👎 / 🚀, под сводкой - «стоило разобрать». По этим ответам считается /stats.")


def process_updates(updates, storage, telegram) -> int:
    """Обрабатывает события. Возвращает, сколько ответов/команд принято. Чужие чаты игнорируются."""
    owner = telegram.owner_chat()
    handled = 0
    for upd in updates or []:
        cq = upd.get("callback_query")
        msg = upd.get("message")
        try:
            if cq:
                handled += _handle_callback(cq, owner, storage, telegram)
            elif msg:
                handled += _handle_message(msg, owner, storage, telegram)
        except Exception as exc:  # noqa: BLE001 - одно битое событие не должно ронять разбор остальных
            log.warning("не удалось обработать событие Telegram: %s", type(exc).__name__)
    return handled


def _chat_id(message) -> str:
    return str(((message or {}).get("chat") or {}).get("id", ""))


def _handle_callback(cq, owner, storage, telegram) -> int:
    message = cq.get("message") or {}
    if not owner or _chat_id(message) != owner:
        log.warning("нажатие кнопки из чужого чата проигнорировано")
        return 0
    data = cq.get("data")
    parsed = parse_callback(data)
    if parsed is None:
        telegram.answer_callback(cq.get("id"), "")
        return 0
    idea_id, value = parsed
    if storage.get_idea(idea_id) is None:
        telegram.answer_callback(cq.get("id"), "Эта идея уже не найдена")
        return 0
    storage.add_feedback(idea_id, value)
    telegram.answer_callback(cq.get("id"), THANKS[value])
    keyboard = (message.get("reply_markup") or {}).get("inline_keyboard")
    if keyboard and message.get("message_id") is not None:
        telegram.edit_keyboard(_chat_id(message), message["message_id"], mark_choice(keyboard, data))
    log.info("Обратная связь: идея %d -> %s", idea_id, value)
    return 1


def _handle_message(msg, owner, storage, telegram) -> int:
    if not owner or _chat_id(msg) != owner:
        return 0
    text = (msg.get("text") or "").strip().lower()
    command = text.split()[0].split("@")[0] if text else ""
    if command == "/stats":
        telegram.reply(owner, metrics.format_stats(metrics.compute(storage)))
        return 1
    if command in ("/help", "/start"):
        telegram.reply(owner, HELP)
        return 1
    return 0
