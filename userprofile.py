"""Профиль пользователя для агентов 2 и 3: где живёт, бюджет, навыки, время. Файл profile.md.
(Модуль назван userprofile, чтобы не перекрывать стандартный модуль Python profile.)

Профиль пишете вы сами, поэтому он считается доверенным. Пока в файле осталось слово-маркер
ЗАПОЛНИТЕ, этапы 2-3 выключены, а идеи приходят как раньше (из этапа 1).
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PLACEHOLDER = "ЗАПОЛНИТЕ"
MAX_CHARS = 4000


def load(path=None):
    """Текст профиля или None, если он не задан, пуст или не заполнен до конца.

    Источники по порядку: явный `path`; переменная PROFILE_TEXT (удобно для Docker: всё в .env,
    переводы строк пишутся как \\n); файл PROFILE_PATH; profile.md рядом со скриптом.
    """
    text = None
    if path:
        p = Path(path)
        text = p.read_text(encoding="utf-8") if p.exists() else None
    elif os.getenv("PROFILE_TEXT"):
        text = os.environ["PROFILE_TEXT"].replace("\\n", "\n")
    else:
        p = Path(os.getenv("PROFILE_PATH") or BASE_DIR / "profile.md")
        text = p.read_text(encoding="utf-8") if p.exists() else None
    text = (text or "").strip()
    if not text or PLACEHOLDER in text:
        return None
    return text[:MAX_CHARS]
