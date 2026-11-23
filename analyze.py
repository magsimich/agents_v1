"""Анализ новых материалов нейронкой: ищем идеи заработка. Ответ строго проверяет pydantic.

Нейронка получает тексты материалов отдельным блоком <posts> как недоверенные данные.
Идея принимается, только если проходит схему; в её тексте запрещены ссылки, @-упоминания
и разметка (текст уходит вам в Telegram). Ссылку на источник добавляет код, а не модель.
"""
import html
import json
import logging
import re
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

import config
import llm
from agent.prompts import FORMAT_HINT, INSTRUCTION, SOLO_HINT, SYSTEM_PROMPT
from models import Item

log = logging.getLogger(__name__)

_BAD_TEXT = re.compile(r"https?:|www\.|t\.me|tg://|@\w|[<>`]", re.I)
_LIMITS = {"niche": 80, "method": 300, "income": 100, "takeaway": 300}   # те же, что в Field(max_length=...)


class Idea(BaseModel):
    """Идея заработка из одного материала. Всё, что не подходит под схему, отбрасывается."""

    model_config = ConfigDict(extra="forbid")

    post: int = Field(ge=1)  # номер материала в запросе
    niche: str = Field(min_length=2, max_length=80)
    method: str = Field(min_length=10, max_length=300)
    income: str = Field(min_length=1, max_length=100)
    credibility: float = Field(ge=0, le=1)
    takeaway: str = Field(min_length=10, max_length=300)

    @field_validator("niche", "method", "income", "takeaway", mode="before")
    @classmethod
    def trim_too_long(cls, value, info):
        """Слишком длинный текст обрезаем, а не отбрасываем идею: нейронка легко превышает лимит на пару слов."""
        limit = _LIMITS[info.field_name]
        if isinstance(value, str) and len(value) > limit:
            cut = value[: limit - 1]
            if " " in cut:
                cut = cut.rsplit(" ", 1)[0]          # по границе слова
            return cut.rstrip(" ,.;:-") + "…"
        return value

    @field_validator("niche", "method", "income", "takeaway")
    @classmethod
    def plain_text_only(cls, value: str) -> str:
        if _BAD_TEXT.search(value):
            raise ValueError("ссылки, упоминания и разметка запрещены")
        return " ".join(value.split())


@dataclass
class Analysis:
    ideas: list = field(default_factory=list)      # [(Item, Idea)]
    processed: list = field(default_factory=list)  # материалы, по которым получен и разобран ответ
    failed: list = field(default_factory=list)     # вызов не удался или ответ не разобрать


# --- Запрос --------------------------------------------------------------------


def _esc(text, limit: int) -> str:
    cleaned = " ".join(str(text or "").split())[:limit]
    # экранируем < > &, чтобы материал не мог закрыть блок <posts> или открыть свой
    return html.escape(cleaned, quote=True)


esc = _esc  # общий помощник: экранирование недоверенного текста для блоков запроса


def build_block(items) -> str:
    lines = ["<posts>"]
    for n, it in enumerate(items, start=1):
        lines.append(f'<post id="{n}" source="{_esc(it.source, 40)}" score="{int(it.score or 0)}">')
        lines.append(f"<title>{_esc(it.title, 300)}</title>")
        text = _esc(it.text, config.ANALYZE_TEXT_CHARS)
        if text:
            lines.append(f"<text>{text}</text>")
        lines.append("</post>")
    lines.append("</posts>")
    return "\n".join(lines)


# --- Разбор ответа ------------------------------------------------------------------


def find_json(text: str, key: str = "ideas"):
    """Достаёт JSON-объект с ключом key, даже если вокруг него мусор (```json, заголовки, реклама)."""
    decoder, pos = json.JSONDecoder(), text.find("{")
    while pos != -1:
        try:
            obj, _ = decoder.raw_decode(text, pos)
            if isinstance(obj, dict) and key in obj:
                return obj
        except ValueError:
            pass
        pos = text.find("{", pos + 1)
    return None


def parse_ideas(text: str, n_items: int):
    """Возвращает (идеи, fatal). fatal=True: ответ не разобрать целиком, пакет стоит повторить позже."""
    data = find_json(text)
    if data is None or not isinstance(data["ideas"], list):
        return [], True
    best = {}  # одна идея на материал: оставляем самую достоверную
    for raw in data["ideas"]:
        label = _post_label(raw)
        try:
            idea = Idea.model_validate(raw)
        except ValidationError as exc:
            log.warning("идея отброшена (%s): %s", label, _why(exc))
            continue
        if idea.post > n_items:
            log.warning("идея отброшена (%s): номер поста вне диапазона 1..%d", label, n_items)
            continue
        if idea.post in best:
            log.info("для поста %d пришло несколько идей, оставляю самую достоверную", idea.post)
        if idea.post not in best or idea.credibility > best[idea.post].credibility:
            best[idea.post] = idea
    return list(best.values()), False


def _post_label(raw) -> str:
    post = raw.get("post") if isinstance(raw, dict) else None
    return f"пост {post}" if isinstance(post, int) and not isinstance(post, bool) else "пост ?"


def _why(exc: ValidationError) -> str:
    """Причина отбраковки: поля и тип ошибки. Само значение не пишем: оно из ответа нейронки и из поста."""
    parts = [
        f"{'.'.join(str(p) for p in e['loc']) or 'идея'}: {e['msg']}"
        for e in exc.errors(include_input=False, include_url=False)
    ]
    return "; ".join(parts)[:300]


# --- Анализ ---------------------------------------------------------------------------


def analyze(items, ask=None, solo=False) -> Analysis:
    ask = ask or llm.ask  # ищем в момент вызова, чтобы в тестах можно было подменить
    out = Analysis()
    size = config.ANALYZE_BATCH
    for start in range(0, len(items), size):
        chunk = items[start : start + size]
        instruction = f"{INSTRUCTION} {SOLO_HINT}" if solo else INSTRUCTION
        user = f"{instruction}\n\n{FORMAT_HINT}\n\n{build_block(chunk)}"
        try:
            text = ask(SYSTEM_PROMPT, user)
        except llm.LLMError as exc:
            log.error("нейронка не ответила по %d материалам: %s", len(chunk), exc)
            out.failed.extend(chunk)
            continue
        ideas, fatal = parse_ideas(text, len(chunk))
        if fatal:
            log.warning("ответ нейронки не удалось разобрать, повторю позже (%d материалов)", len(chunk))
            out.failed.extend(chunk)
            continue
        out.processed.extend(chunk)
        out.ideas.extend((chunk[idea.post - 1], idea) for idea in ideas)
    return out
