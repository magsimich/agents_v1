"""Общие правила для текста от нейронки, который уйдёт человеку в Telegram.

Ссылки, @-упоминания и разметка запрещены: через них недоверенный пост мог бы заставить нейронку
прислать спам или фишинг. Ссылки на источники подставляет код, а не модель.
"""
import re

_BAD = re.compile(r"https?:|www\.|t\.me|tg://|@\w|[<>`]", re.I)


def trim(value, limit: int):
    """Слишком длинный текст обрезаем по границе слова, а не отбрасываем всю запись."""
    if isinstance(value, str) and len(value) > limit:
        cut = value[: limit - 1]
        if " " in cut:
            cut = cut.rsplit(" ", 1)[0]
        return cut.rstrip(" ,.;:-") + "…"
    return value


def plain(value: str) -> str:
    """Бросает ValueError, если в тексте есть ссылка, упоминание или разметка; убирает лишние пробелы."""
    if _BAD.search(value):
        raise ValueError("ссылки, упоминания и разметка запрещены")
    return " ".join(value.split())
