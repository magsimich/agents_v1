"""Приём ответов из Telegram: нажатия кнопок и команды (Bot API, getUpdates). Токен берётся из .env.

Все функции безопасны: при сбое сети или отказе Telegram они пишут в лог только тип ошибки (в адресе запроса
есть токен) и возвращают None, цикл от этого не падает.
"""
import logging
import os

import requests

from util import redact

log = logging.getLogger(__name__)

API = "https://api.telegram.org"


def configured() -> bool:
    return bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))


def owner_chat():
    return (os.getenv("TELEGRAM_CHAT_ID") or "").strip()


def _call(method: str, payload: dict, timeout: float = 15):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        return None
    try:
        r = requests.post(f"{API}/bot{token}/{method}", json=payload, timeout=timeout)
    except requests.RequestException as exc:
        log.warning("Telegram %s: сеть (%s)", method, type(exc).__name__)
        return None
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code != 200 or not data.get("ok"):
        log.warning("Telegram %s отклонил запрос: %d %s", method, r.status_code,
                    redact(str(data.get("description", "")))[:150])
        return None
    return data.get("result")


def get_updates(offset: int = 0, timeout: int = 0):
    """Новые события (нажатия кнопок и сообщения). timeout > 0 - долгий опрос: Telegram ждёт событий."""
    return _call("getUpdates", {"offset": offset, "timeout": timeout,
                                "allowed_updates": ["callback_query", "message"]}, timeout=timeout + 10)


def answer_callback(callback_id: str, text: str = ""):
    return _call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:180]})


def edit_keyboard(chat_id, message_id, keyboard):
    return _call("editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id,
                                            "reply_markup": {"inline_keyboard": keyboard}})


def reply(chat_id, text: str):
    return _call("sendMessage", {"chat_id": chat_id, "text": text[:4000], "parse_mode": "HTML",
                                 "disable_web_page_preview": True})
