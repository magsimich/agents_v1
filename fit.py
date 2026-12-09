"""Агент 2: подходит ли идея лично мне (навыки, деньги, время, место жительства).

Профиль (profile.md) пишет сам пользователь и он доверенный; идеи пришли из недоверенных постов.
Ответ строго проверяется: непрошедший вердикт не используется, идея получает повторную попытку.
"""
import logging
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

import analyze
import config
import llm
import textsafe
from agent.prompts_stages import FIT_FORMAT, FIT_INSTRUCTION, FIT_SYSTEM

log = logging.getLogger(__name__)

_LIMITS = {"skills": 250, "money": 250, "time": 200, "local": 300, "why": 400, "adapted": 300, "payout": 250}
_TEXT_FIELDS = tuple(_LIMITS)


def has_adaptation(adapted) -> bool:
    """Есть ли облегчённая версия: пусто, «нет» и подобное значат, что её не нашлось."""
    text = (adapted or "").strip().lower().rstrip(".!")
    return bool(text) and text not in {"нет", "no", "none", "-", "—"}


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea: int = Field(ge=1)  # номер идеи в запросе
    fit: float = Field(ge=0, le=1)  # подходит ли идея как она описана
    decision: Literal["deep", "skip"]
    skills: str = Field(min_length=3, max_length=250)
    money: str = Field(min_length=3, max_length=250)
    time: str = Field(min_length=3, max_length=200)
    local: str = Field(min_length=3, max_length=300)
    why: str = Field(min_length=5, max_length=400)
    # Новые поля необязательны: у старых вердиктов в базе их нет
    payout: str = Field(default="", max_length=250)  # как получить деньги в вашей стране и насколько это проверено
    adapted: str = Field(default="", max_length=300)  # облегчённая версия идеи под вас
    adapted_fit: float | None = Field(default=None, ge=0, le=1)

    @field_validator(*_TEXT_FIELDS, mode="before")
    @classmethod
    def _trim(cls, value, info):
        return textsafe.trim(value, _LIMITS[info.field_name])

    @field_validator(*_TEXT_FIELDS)
    @classmethod
    def _plain(cls, value: str) -> str:
        return textsafe.plain(value)

    @property
    def best_fit(self) -> float:
        """Лучшая из оценок: сама идея или её облегчённая версия (если она есть)."""
        if has_adaptation(self.adapted) and self.adapted_fit is not None:
            return max(self.fit, self.adapted_fit)
        return self.fit


def bypass_verdict() -> dict:
    """Вердикт-заглушка: агента 2 в схеме связей нет, идея идёт в глубокий анализ без оценки «подходит ли вам».

    Поле bypassed говорит остальному коду не показывать выдуманные проценты и не выдавать пропуск за оценку."""
    note = "не оценивалось: агент 2 отключён в схеме связей"
    return {"idea": 1, "fit": 0.0, "decision": "deep", "skills": note, "money": note, "time": note, "local": note,
            "why": "Оценка «подходит ли вам» пропущена: агент 2 отключён в схеме связей", "payout": "", "adapted": "",
            "adapted_fit": None, "bypassed": True}


@dataclass
class FitResult:
    verdicts: dict = field(default_factory=dict)   # id идеи в базе -> Verdict
    failed: list = field(default_factory=list)     # id идей без валидного вердикта: повторим позже


def build_block(entries, profile: str) -> str:
    """entries: [(строка идеи из базы, материал-источник)]. Профиль - доверенный, идеи - недоверенные."""
    lines = ["<my_profile>", analyze.esc(profile, 4000), "</my_profile>", "<ideas>"]
    for n, (row, item) in enumerate(entries, start=1):
        lines.append(f'<idea id="{n}" credibility="{float(row["credibility"] or 0):.2f}">')
        for tag, limit in (("niche", 80), ("method", 300), ("income", 100), ("takeaway", 300)):
            lines.append(f"<{tag}>{analyze.esc(row[tag], limit)}</{tag}>")
        if item is not None:
            lines.append(f"<source_title>{analyze.esc(item.title, 200)}</source_title>")
            snippet = analyze.esc(item.text, config.FIT_SOURCE_CHARS)
            if snippet:
                lines.append(f"<source_text>{snippet}</source_text>")
        lines.append("</idea>")
    lines.append("</ideas>")
    return "\n".join(lines)


def parse_verdicts(text: str, n_ideas: int):
    """Возвращает {номер идеи в запросе: Verdict} или None, если ответ не разобрать целиком."""
    data = analyze.find_json(text, "verdicts")
    if data is None or not isinstance(data["verdicts"], list):
        return None
    out = {}
    for raw in data["verdicts"]:
        label = analyze._post_label(raw).replace("пост", "идея")
        try:
            verdict = Verdict.model_validate(raw)
        except ValidationError as exc:
            log.warning("вердикт отброшен (%s): %s", label, analyze._why(exc))
            continue
        if verdict.idea > n_ideas:
            log.warning("вердикт отброшен (%s): номер вне диапазона 1..%d", label, n_ideas)
            continue
        out.setdefault(verdict.idea, verdict)
    return out


def evaluate(entries, profile: str, ask=None) -> FitResult:
    """entries: [(строка идеи, материал)]. Одним запросом оценивает до FIT_BATCH идей."""
    ask = ask or llm.ask
    result = FitResult()
    user = f"{FIT_INSTRUCTION}\n\n{FIT_FORMAT}\n\n{build_block(entries, profile)}"
    try:
        text = ask(FIT_SYSTEM, user)
    except llm.LLMError as exc:
        log.error("агент 2: нейронка не ответила: %s", exc)
        result.failed = [row["id"] for row, _ in entries]
        return result
    parsed = parse_verdicts(text, len(entries))
    if parsed is None:
        log.warning("агент 2: ответ не удалось разобрать, повторю позже")
        result.failed = [row["id"] for row, _ in entries]
        return result
    for n, (row, _item) in enumerate(entries, start=1):
        if n in parsed:
            result.verdicts[row["id"]] = parsed[n]
        else:
            result.failed.append(row["id"])
    return result
