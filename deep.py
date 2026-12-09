"""Агент 3: глубокий анализ идеи. Ищет, как это реализовать, и реальные кейсы.

Поиск и загрузку страниц делает КОД: у нейронки нет инструментов, она только (1) придумывает поисковые
запросы и (2) пишет отчёт по найденным источникам. Так нейронка не может, например, пойти по ссылке
из недоверенного поста. Источники: полнотекстовый поиск Hacker News (истории и комментарии) и страницы,
на которые они ведут (загрузка идёт через безопасный util.safe_get). Ссылки в отчёте подставляет код
по номерам источников, а не нейронка.
"""
import json
import logging
from dataclasses import asdict, dataclass
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

import analyze
import config
import enrich
import llm
import textsafe
from agent.prompts_stages import (
    DEEP_FORMAT, DEEP_INSTRUCTION, DEEP_SYSTEM, PLAN_FORMAT, PLAN_INSTRUCTION, PLAN_SYSTEM,
)
from util import clean_html

log = logging.getLogger(__name__)

HN_SEARCH = "https://hn.algolia.com/api/v1/search"
HN_ITEM = "https://news.ycombinator.com/item?id={}"


class DeepError(Exception):
    """Глубокий анализ не удался (нейронка не ответила или отчёт не прошёл проверку). Повторим позже."""


def _adapted(verdict: dict) -> bool:
    """Есть ли в сохранённом вердикте облегчённая версия (у старых вердиктов полей нет)."""
    from fit import has_adaptation

    return has_adaptation(verdict.get("adapted"))


@dataclass
class Source:
    id: int
    kind: str      # origin | hn_story | hn_comment
    title: str
    url: str
    text: str


# --- Отчёт (строгая схема, как и у остальных агентов) ----------------------------------------


class _Texts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    LIMITS: ClassVar[dict] = {}   # поле -> максимальная длина текста; больше - обрезаем

    @field_validator("*", mode="before")
    @classmethod
    def _trim(cls, value, info):
        limit = cls.LIMITS.get(info.field_name)
        return textsafe.trim(value, limit) if limit else value

    @field_validator("*")
    @classmethod
    def _plain(cls, value):
        return textsafe.plain(value) if isinstance(value, str) else value


class Step(_Texts):
    LIMITS: ClassVar[dict] = {"step": 200, "cost": 80, "time": 60}
    step: str = Field(min_length=5, max_length=200)
    cost: str = Field(min_length=1, max_length=80)
    time: str = Field(min_length=1, max_length=60)


class Case(_Texts):
    LIMITS: ClassVar[dict] = {"what": 250, "result": 150}
    source: int = Field(ge=1)
    what: str = Field(min_length=10, max_length=250)
    result: str = Field(min_length=1, max_length=150)


class Report(_Texts):
    LIMITS: ClassVar[dict] = {"summary": 500, "budget": 250, "risks": 400, "local": 300, "verdict": 300, "next_action": 250}
    summary: str = Field(min_length=20, max_length=500)
    steps: list[Step] = Field(min_length=1, max_length=7)
    cases: list[Case] = Field(default_factory=list, max_length=5)
    budget: str = Field(min_length=5, max_length=250)
    risks: str = Field(min_length=5, max_length=400)
    local: str = Field(min_length=5, max_length=300)
    verdict: str = Field(min_length=10, max_length=300)
    next_action: str = Field(min_length=5, max_length=250)

    @field_validator("steps", mode="before")
    @classmethod
    def _cap_steps(cls, value):
        return value[:7] if isinstance(value, list) else value

    @field_validator("cases", mode="before")
    @classmethod
    def _cap_cases(cls, value):
        return value[:5] if isinstance(value, list) else value


# --- Шаг 1: поисковые запросы ------------------------------------------------------------------


def parse_queries(text: str) -> list:
    data = analyze.find_json(text, "queries")
    raw = data["queries"] if data and isinstance(data["queries"], list) else []
    out = []
    for q in raw:
        if not isinstance(q, str):
            continue
        q = " ".join(q.split())
        if not 3 <= len(q) <= 80:
            continue
        try:
            q = textsafe.plain(q)
        except ValueError:
            continue
        if q.lower() not in (x.lower() for x in out):
            out.append(q)
    return out[: config.DEEP_QUERIES]


def plan_queries(item, idea_row, ask=None, adapted: str = "") -> list:
    """Запросы для поиска. Если нейронка не помогла, ищем по заголовку исходного поста."""
    ask = ask or llm.ask
    lines = [
        "<idea>",
        f"<niche>{analyze.esc(idea_row['niche'], 80)}</niche>",
        f"<method>{analyze.esc(idea_row['method'], 300)}</method>",
        f"<source_title>{analyze.esc(item.title, 200)}</source_title>",
    ]
    if adapted:
        lines.append(f"<adapted>{analyze.esc(adapted, 300)}</adapted>")
    block = "\n".join(lines + ["</idea>"])
    try:
        queries = parse_queries(ask(PLAN_SYSTEM, f"{PLAN_INSTRUCTION}\n\n{PLAN_FORMAT}\n\n{block}"))
    except llm.LLMError as exc:
        log.warning("агент 3: план запросов не получен (%s), ищу по заголовку", exc)
        queries = []
    return queries or [textsafe.trim(" ".join(item.title.split()), 80)]


# --- Шаг 2: поиск и загрузка источников (только код) ------------------------------------------


def _hn(session, query: str, tag: str, n: int) -> list:
    try:
        r = session.get(HN_SEARCH, params={"query": query, "tags": tag, "hitsPerPage": n}, timeout=20)
        r.raise_for_status()
        return r.json().get("hits", [])
    except Exception as exc:  # noqa: BLE001 - сбой одного запроса не должен ронять исследование
        log.warning("поиск HN %r (%s) не удался: %s", query, tag, exc)
        return []


def gather_sources(session, item, queries) -> list:
    """Исходный пост + истории и комментарии HN по запросам + страницы, на которые ведут истории."""
    sources = [Source(1, "origin", item.title, item.url, clean_html(item.text)[: config.DEEP_ORIGIN_CHARS])]
    stories, comments = {}, {}
    for q in queries:
        for h in _hn(session, q, "story", 5):
            oid, title = h.get("objectID"), h.get("title")
            if oid and title and (oid not in stories or (h.get("points") or 0) > (stories[oid].get("points") or 0)):
                stories[oid] = h
        for h in _hn(session, q, "comment", 4):
            oid = h.get("objectID")
            if oid and len(clean_html(h.get("comment_text") or "")) >= 80:
                comments[oid] = h

    seen = {item.url}
    pages = 0
    for h in sorted(stories.values(), key=lambda h: -(h.get("points") or 0))[: config.DEEP_PAGES + 3]:
        url = h.get("url") or HN_ITEM.format(h["objectID"])
        if url in seen:
            continue
        seen.add(url)
        text = clean_html(h.get("story_text") or "")
        external = h.get("url")
        if external and pages < config.DEEP_PAGES and not enrich._skip(external, config.FULLTEXT_SKIP_HOSTS):
            pages += 1                                   # считаем попытки: время исследования ограничено
            text = enrich.fetch_fulltext(session, external, config.DEEP_SOURCE_CHARS) or text
        sources.append(Source(len(sources) + 1, "hn_story", h["title"], url, text[: config.DEEP_SOURCE_CHARS]))

    for h in sorted(comments.values(), key=lambda h: -len(h.get("comment_text") or ""))[: config.DEEP_COMMENTS]:
        title = h.get("story_title") or "Комментарий на Hacker News"
        sources.append(Source(len(sources) + 1, "hn_comment", title, HN_ITEM.format(h["objectID"]),
                              clean_html(h["comment_text"])[: config.DEEP_SOURCE_CHARS]))
    return sources


# --- Шаг 3: отчёт ------------------------------------------------------------------------------


def build_deep_block(profile: str, idea_row, verdict: dict, sources) -> str:
    e = analyze.esc
    lines = ["<my_profile>", e(profile, 4000), "</my_profile>", "<idea>"]
    for tag, limit in (("niche", 80), ("method", 300), ("income", 100), ("takeaway", 300)):
        lines.append(f"<{tag}>{e(idea_row[tag], limit)}</{tag}>")
    lines.append("<fit_verdict skipped=\"true\">" if verdict.get("bypassed") else f'<fit_verdict fit="{float(verdict.get("fit", 0)):.2f}">')
    for tag in ("skills", "money", "time", "local", "why"):
        lines.append(f"<{tag}>{e(verdict.get(tag, ''), 300)}</{tag}>")
    if verdict.get("payout"):
        lines.append(f"<payout>{e(verdict['payout'], 300)}</payout>")
    if _adapted(verdict):
        lines.append(f'<adapted fit="{float(verdict.get("adapted_fit") or 0):.2f}">{e(verdict["adapted"], 300)}</adapted>')
    lines += ["</fit_verdict>", "</idea>", "<sources>"]
    for s in sources:
        lines.append(f'<source id="{s.id}" kind="{s.kind}">')
        lines.append(f"<title>{e(s.title, 200)}</title>")
        if s.text:
            lines.append(f"<text>{e(s.text, config.DEEP_ORIGIN_CHARS)}</text>")
        lines.append("</source>")
    lines.append("</sources>")
    return "\n".join(lines)


def parse_report(text: str, n_sources: int) -> Report:
    data = analyze.find_json(text, "report")
    if data is None or not isinstance(data["report"], dict):
        raise DeepError("ответ нейронки не удалось разобрать")
    try:
        report = Report.model_validate(data["report"])
    except ValidationError as exc:
        raise DeepError(f"отчёт не прошёл проверку: {analyze._why(exc)}") from exc
    known = [c for c in report.cases if 1 <= c.source <= n_sources]   # кейс со ссылкой на несуществующий источник - выдумка
    if len(known) != len(report.cases):
        log.warning("агент 3: отброшено кейсов с несуществующим источником: %d", len(report.cases) - len(known))
    return report.model_copy(update={"cases": known})


def research(session, item, idea_row, verdict: dict, profile: str, ask=None):
    """Возвращает (Report, [Source]) или бросает DeepError."""
    ask = ask or llm.ask
    queries = plan_queries(item, idea_row, ask, adapted=verdict.get("adapted", "") if _adapted(verdict) else "")
    sources = gather_sources(session, item, queries)
    log.info("агент 3: запросов %d, источников %d", len(queries), len(sources))
    user = f"{DEEP_INSTRUCTION}\n\n{DEEP_FORMAT}\n\n{build_deep_block(profile, idea_row, verdict, sources)}"
    try:
        text = ask(DEEP_SYSTEM, user)
    except llm.LLMError as exc:
        raise DeepError(f"нейронка не ответила: {exc}") from exc
    return parse_report(text, len(sources)), sources, queries


def dump(report: Report, sources, queries) -> str:
    """JSON для хранения в базе: отчёт, источники (без текстов) и запросы."""
    return json.dumps({
        "report": report.model_dump(),
        "sources": [{k: v for k, v in asdict(s).items() if k != "text"} for s in sources],
        "queries": list(queries),
    }, ensure_ascii=False)
