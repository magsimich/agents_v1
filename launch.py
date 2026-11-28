"""Агент 4 («Запуск»): подробный план запуска для идеи, которую вы смахнули влево на сайте.

Работает так же, как агент 3: поиск и загрузку источников делает КОД (полнотекстовый поиск Hacker News и
страницы, на которые он ведёт), нейронка только пишет план по найденному. Ссылки подставляет код по номерам
источников, выдуманные конкуренты (с несуществующим номером источника) отбрасываются.
"""
import json
import logging
from dataclasses import asdict
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

import analyze
import config
import deep
import llm
import textsafe
from agent.prompts_launch import LAUNCH_FORMAT, LAUNCH_INSTRUCTION, LAUNCH_SYSTEM
from deep import DeepError

log = logging.getLogger(__name__)

# Слова, которые добавляются к запросам агента 3: ищем цены, конкурентов и первых клиентов
EXTRA_WORDS = ("pricing competitors", "first customers")


class _Texts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    LIMITS: ClassVar[dict] = {}

    @field_validator("*", mode="before")
    @classmethod
    def _trim(cls, value, info):
        limit = cls.LIMITS.get(info.field_name)
        return textsafe.trim(value, limit) if limit else value

    @field_validator("*")
    @classmethod
    def _plain(cls, value):
        return textsafe.plain(value) if isinstance(value, str) else value


def _clean_list(value, limit):
    """Список коротких строк: обрезаем длинные, ссылки и разметку не пропускаем."""
    if not isinstance(value, list):
        return value
    return [textsafe.trim(v, limit) if isinstance(v, str) else v for v in value]


def _plain_list(value):
    return [textsafe.plain(v) for v in value]


class Week(_Texts):
    LIMITS: ClassVar[dict] = {"title": 60}
    title: str = Field(min_length=3, max_length=60)
    tasks: list[str] = Field(min_length=1, max_length=5)

    @field_validator("tasks", mode="before")
    @classmethod
    def _cap(cls, v):
        return _clean_list(v[:5] if isinstance(v, list) else v, 140)

    @field_validator("tasks")
    @classmethod
    def _tasks_plain(cls, v):
        return _plain_list(v)


class Competitor(_Texts):
    LIMITS: ClassVar[dict] = {"name": 50, "note": 170}
    name: str = Field(min_length=2, max_length=50)
    note: str = Field(min_length=3, max_length=170)
    source: int = Field(ge=1)


class Plan(_Texts):
    LIMITS: ClassVar[dict] = {"headline": 160, "mvp": 350, "pricing": 280, "metrics": 280, "budget": 180}
    headline: str = Field(min_length=10, max_length=160)
    validation: list[str] = Field(min_length=1, max_length=5)
    mvp: str = Field(min_length=10, max_length=350)
    weeks: list[Week] = Field(min_length=1, max_length=4)
    pricing: str = Field(min_length=5, max_length=280)
    channels: list[str] = Field(min_length=1, max_length=5)
    competitors: list[Competitor] = Field(default_factory=list, max_length=4)
    metrics: str = Field(min_length=5, max_length=280)
    risks: list[str] = Field(min_length=1, max_length=4)
    budget: str = Field(min_length=3, max_length=180)

    @field_validator("validation", mode="before")
    @classmethod
    def _v_cap(cls, v):
        return _clean_list(v[:5] if isinstance(v, list) else v, 170)

    @field_validator("channels", mode="before")
    @classmethod
    def _c_cap(cls, v):
        return _clean_list(v[:5] if isinstance(v, list) else v, 140)

    @field_validator("risks", mode="before")
    @classmethod
    def _r_cap(cls, v):
        return _clean_list(v[:4] if isinstance(v, list) else v, 180)

    @field_validator("weeks", "competitors", mode="before")
    @classmethod
    def _cap_objs(cls, v):
        return v[:4] if isinstance(v, list) else v

    @field_validator("validation", "channels", "risks")
    @classmethod
    def _lists_plain(cls, v):
        return _plain_list(v)


def _scrub(value):
    """Знаки сравнения нейронка пишет по делу («<10 клиентов»), а они запрещены как разметка: заменяем словами,
    а не отбраковываем весь план. Ссылки и @-упоминания по-прежнему отбрасываются проверкой textsafe.plain."""
    if isinstance(value, str):
        return (value.replace("<=", "не более ").replace(">=", "не менее ")
                .replace("<", "менее ").replace(">", "более ").replace("`", ""))
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items()}
    return value


def parse_plan(text: str, n_sources: int) -> Plan:
    data = analyze.find_json(text, "plan")
    if data is None or not isinstance(data["plan"], dict):
        raise DeepError("ответ нейронки не удалось разобрать")
    try:
        plan = Plan.model_validate(_scrub(data["plan"]))
    except ValidationError as exc:
        raise DeepError(f"план не прошёл проверку: {analyze._why(exc)}") from exc
    known = [c for c in plan.competitors if 1 <= c.source <= n_sources]   # конкурент без источника - выдумка
    if len(known) != len(plan.competitors):
        log.warning("агент 4: отброшено конкурентов с несуществующим источником: %d", len(plan.competitors) - len(known))
    return plan.model_copy(update={"competitors": known})


def queries_for(report_data, item, idea_row, ask, verdict) -> list:
    """Запросы агента 3 (они уже в базе) + слова про цены и клиентов. Если их нет, строим заново."""
    base = [q for q in (report_data or {}).get("queries", []) if isinstance(q, str)]
    if not base:
        base = deep.plan_queries(item, idea_row, ask,
                                 adapted=verdict.get("adapted", "") if deep._adapted(verdict) else "")
    out = list(base[:2])
    for q in base[:2]:
        for extra in EXTRA_WORDS:
            out.append(textsafe.trim(f"{q} {extra}", 80))
    seen, uniq = set(), []
    for q in out:
        if q.lower() not in seen:
            seen.add(q.lower())
            uniq.append(q)
    return uniq[: config.LAUNCH_QUERIES]


def build_block(profile: str, idea_row, verdict: dict, report: dict, sources) -> str:
    e = analyze.esc
    parts = []
    inner = [f"<{t}>{e(report[t], 400)}</{t}>" for t in ("summary", "budget", "risks", "local", "verdict") if report.get(t)]
    if inner:
        parts.append("<earlier_report>\n" + "\n".join(inner) + "\n</earlier_report>")
    parts.append(deep.build_deep_block(profile, idea_row, verdict, sources))
    return "\n".join(parts)


def research(session, item, idea_row, verdict: dict, report_data, profile, ask=None):
    """Возвращает (Plan, [Source], запросы) или бросает DeepError."""
    ask = ask or llm.ask
    profile = profile or "(профиль не задан: исходите из того, что бюджет и время небольшие)"
    queries = queries_for(report_data, item, idea_row, ask, verdict)
    sources = deep.gather_sources(session, item, queries)
    log.info("агент 4: запросов %d, источников %d", len(queries), len(sources))
    block = build_block(profile, idea_row, verdict, (report_data or {}).get("report") or {}, sources)
    user = f"{LAUNCH_INSTRUCTION}\n\n{LAUNCH_FORMAT}\n\n{block}"
    for attempt in (1, 2):
        try:
            text = ask(LAUNCH_SYSTEM, user)
        except llm.LLMError as exc:
            raise DeepError(f"нейронка не ответила: {exc}") from exc
        try:
            return parse_plan(text, len(sources)), sources, queries
        except DeepError as exc:
            if attempt == 2:
                raise
            # одна повторная попытка: говорим нейронке, что не прошло проверку (текст ошибки без значений из ответа)
            log.warning("агент 4: план отклонён (%s), прошу переписать", exc)
            user = (f"{LAUNCH_INSTRUCTION}\n\n{LAUNCH_FORMAT}\n\n{block}\n\nYour previous reply was rejected: {exc}. "
                    "Reply again with ONLY the JSON object. Do not use URLs, www, t.me, @mentions or the characters < > ` in any field.")
    raise DeepError("план не получен")  # недостижимо: нужно для проверки типов


def dump(plan: Plan, sources, queries) -> str:
    """JSON для базы: план, источники (без текстов) и запросы."""
    return json.dumps({
        "plan": plan.model_dump(),
        "sources": [{k: v for k, v in asdict(s).items() if k != "text"} for s in sources],
        "queries": list(queries),
    }, ensure_ascii=False)


def dump_error(message: str) -> str:
    return json.dumps({"error": message[:300]}, ensure_ascii=False)
