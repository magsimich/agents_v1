"""Профиль пользователя для агентов 2 и 3: где живёт, бюджет, навыки, время. Файл profile.md.
(Модуль назван userprofile, чтобы не перекрывать стандартный модуль Python profile.)

Профиль пишете вы сами, поэтому он считается доверенным. Пока в файле осталось слово-маркер
ЗАПОЛНИТЕ, этапы 2-3 выключены, а идеи приходят как раньше (из этапа 1).
"""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PLACEHOLDER = "ЗАПОЛНИТЕ"
MAX_CHARS = 4000


def load(path=None):
    """Текст профиля или None, если файла нет, он пуст или не заполнен до конца."""
    p = Path(path) if path else BASE_DIR / "profile.md"
    if not p.exists():
        return None
    text = p.read_text(encoding="utf-8").strip()
    if not text or PLACEHOLDER in text:
        return None
    return text[:MAX_CHARS]
