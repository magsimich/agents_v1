"""Отправка идей в Telegram (Bot API). Токен бота и chat_id берутся из .env.

Не настроен Telegram - сообщения печатаются в консоль, так можно проверить работу без бота.
"""
import html
import logging
import os
import time

import requests

from util import redact

log = logging.getLogger(__name__)

API = "https://api.telegram.org"
MAX_LEN = 4000  # лимит Telegram - 4096 символов


def configured() -> bool:
    return bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))


def format_idea(item, idea) -> str:
    """Текст сообщения. Всё, что пришло от нейронки и из материалов, экранируется."""
    e = html.escape
    link = item.url if item.url.startswith(("http://", "https://")) else ""
    lines = [
        f"💡 <b>{e(idea.niche)}</b> · достоверность {idea.credibility:.0%}",
        f"💰 {e(idea.income)}",
        f"🛠 {e(idea.method)}",
        f"✅ Что можно взять: {e(idea.takeaway)}",
    ]
    title = e(item.title[:150])
    lines.append(f'🔗 <a href="{e(link, quote=True)}">{title}</a>' if link else f"🔗 {title}")
    if item.discussion and item.discussion != item.url and item.discussion.startswith("https://"):
        lines.append(f'💬 <a href="{e(item.discussion, quote=True)}">обсуждение</a>')
    lines.append(f"<i>Источник: {e(item.source)}, очков: {int(item.score or 0)}. "
                 "Данные из поста не проверены, это не финансовый совет.</i>")
    return "\n".join(lines)[:MAX_LEN]


def keyboard(buttons) -> dict:
    """buttons: строки кнопок [[(текст, callback_data), ...], ...] -> reply_markup для Bot API."""
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}


def send(text: str, sleep=time.sleep, buttons=None) -> bool:
    """True - сообщение доставлено (или Telegram не настроен и текст напечатан). False - не вышло.

    buttons - необязательные кнопки под сообщением (см. keyboard)."""
    token, chat_id = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat_id):
        print("[Telegram не настроен, печатаю в консоль]\n" + text + "\n")
        return True

    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if buttons:
        payload["reply_markup"] = keyboard(buttons)
    for attempt in range(1, 4):
        try:
            r = requests.post(f"{API}/bot{token}/sendMessage", json=payload, timeout=15)
        except requests.RequestException as exc:
            # str(exc) содержит URL с токеном - в лог идёт только тип ошибки
            log.warning("Telegram: сеть (%s), попытка %d/3", type(exc).__name__, attempt)
            sleep(2 * attempt)
            continue

        if r.status_code == 200:
            return True
        description = _description(r)
        if r.status_code == 429:  # слишком часто: ждём, сколько просит Telegram
            wait = min(_retry_after(r), 30)
            log.warning("Telegram: 429, жду %d с", wait)
            sleep(wait)
            continue
        if r.status_code >= 500:
            log.warning("Telegram: ошибка сервера %d, попытка %d/3", r.status_code, attempt)
            sleep(2 * attempt)
            continue
        # 400/401/403/404: повтор не поможет (неверный токен/chat_id или вы не нажали Start у бота)
        log.error("Telegram отклонил сообщение: %d %s", r.status_code, description)
        return False

    log.error("Telegram: не удалось отправить сообщение")
    return False


def _description(r) -> str:
    try:
        return redact(str(r.json().get("description", "")))[:200]
    except Exception:  # noqa: BLE001
        return ""


def _retry_after(r, default=5) -> int:
    try:
        return int(r.json().get("parameters", {}).get("retry_after", default))
    except Exception:  # noqa: BLE001
        return default
