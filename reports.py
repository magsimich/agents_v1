"""Сообщения этапов 2 и 3 для Telegram (HTML). Всё, что пришло от нейронки и из источников, экранируется.

Ссылки на источники берутся из списка источников, который собрал код (по номеру из отчёта),
а не из текста нейронки.
"""
import html
import json

import config
from fit import has_adaptation
from notify import MAX_LEN

DISCLAIMER = ("Это не финансовый совет. Кейсы взяты из найденных источников и не проверены, "
              "цифры оценочные.")


def _fit_line(verdict: dict, idea) -> str:
    """Оценка «подходит ли вам»: у идеи как есть и, если нашлась, у облегчённой версии под вас."""
    cred = float(idea["credibility"])
    if verdict.get("bypassed"):
        return f"Оценка «подходит ли вам» пропущена (агент 2 отключён в схеме) · достоверность идеи {cred:.0%}"
    fit = float(verdict.get("fit", 0))
    if has_adaptation(verdict.get("adapted")) and verdict.get("adapted_fit") is not None:
        return (f"Подходит вам: идея как есть {fit:.0%}, облегчённая версия {float(verdict['adapted_fit']):.0%} "
                f"· достоверность идеи {cred:.0%}")
    return f"Подходит вам на {fit:.0%} · достоверность идеи {cred:.0%}"


def _adapted_lines(verdict: dict) -> list:
    lines = []
    if has_adaptation(verdict.get("adapted")):
        lines.append(f"<b>Что делать вам:</b> {html.escape(verdict['adapted'])}")
    if verdict.get("payout"):
        lines.append(f"<b>Выплаты:</b> {html.escape(verdict['payout'])}")
    return lines


def _safe_link(url) -> str:
    return url if isinstance(url, str) and url.startswith(("http://", "https://")) else ""


def _origin_line(item) -> str:
    e = html.escape
    link = _safe_link(getattr(item, "url", ""))
    title = e(item.title[:150])
    return f'🔗 Исходный пост: <a href="{e(link, quote=True)}">{title}</a>' if link else f"🔗 Исходный пост: {title}"


def _report_text(item, idea, verdict, report, sources, steps_n, cases_n) -> str:
    e = html.escape
    lines = [
        f"🔎 <b>{e(idea['niche'])}</b>: глубокий анализ",
        _fit_line(verdict, idea),
        *_adapted_lines(verdict),
        "",
        f"<b>Итог:</b> {e(report['verdict'])}",
        e(report["summary"]),
        "",
        "<b>План:</b>",
    ]
    for n, step in enumerate(report["steps"][:steps_n], start=1):
        lines.append(f"{n}. {e(step['step'])} ({e(step['cost'])}, {e(step['time'])})")

    cases = report.get("cases", [])
    if not cases:
        lines += ["", "<b>Кейсы:</b> в найденных источниках реальных кейсов нет, проверьте сами."]
    elif cases_n:
        lines += ["", "<b>Реальные кейсы:</b>"]
        for case in cases[:cases_n]:
            src = sources.get(case["source"], {})
            link = _safe_link(src.get("url"))
            tail = f' (<a href="{e(link, quote=True)}">источник</a>)' if link else ""
            lines.append(f"• {e(case['what'])}. Результат: {e(case['result'])}{tail}")

    lines += [
        "",
        f"<b>Бюджет:</b> {e(report['budget'])}",
        f"<b>Риски:</b> {e(report['risks'])}",
        f"<b>Для вашего региона:</b> {e(report['local'])}",
        f"<b>Первое действие:</b> {e(report['next_action'])}",
        "",
        _origin_line(item),
        f"<i>{e(DISCLAIMER)}</i>",
    ]
    return "\n".join(lines)


def format_report(item, idea, verdict: dict, data: dict) -> str:
    """Итог глубокого анализа. data - сохранённый deep.dump(): отчёт и источники. Укладывается в лимит Telegram."""
    report = data["report"]
    sources = {s["id"]: s for s in data.get("sources", [])}
    text = ""
    for steps_n, cases_n in ((7, 3), (5, 3), (4, 2), (3, 1), (2, 0)):
        text = _report_text(item, idea, verdict, report, sources, steps_n, cases_n)
        if len(text) <= MAX_LEN:
            return text
    return format_fit_only(item, idea, verdict, note="Отчёт получился слишком длинным для Telegram")


def _plan_text(item, idea, plan, sources, tasks_n, comps_n) -> str:
    e = html.escape
    lines = [f"🚀 <b>{e(idea['niche'])}</b>: план запуска (агент 4)", "", f"<b>Суть:</b> {e(plan['headline'])}", "",
             "<b>Проверка спроса за неделю:</b>"]
    lines += [f"• {e(v)}" for v in plan["validation"]]
    lines += ["", f"<b>Что продавать:</b> {e(plan['mvp'])}", "", "<b>План по неделям:</b>"]
    for n, week in enumerate(plan["weeks"], start=1):
        lines.append(f"{n}. <b>{e(week['title'])}</b>")
        lines += [f"   – {e(t)}" for t in week["tasks"][:tasks_n]]
    lines += ["", f"<b>Цена:</b> {e(plan['pricing'])}", "<b>Где искать клиентов:</b> " + e("; ".join(plan["channels"]))]
    comps = plan.get("competitors", [])[:comps_n]
    if comps:
        lines += ["", "<b>Конкуренты из источников:</b>"]
        for c in comps:
            link = _safe_link(sources.get(c["source"], {}).get("url"))
            tail = f' (<a href="{e(link, quote=True)}">источник</a>)' if link else ""
            lines.append(f"• {e(c['name'])}: {e(c['note'])}{tail}")
    lines += ["", f"<b>Продолжать или остановиться:</b> {e(plan['metrics'])}", "<b>Риски:</b> " + e("; ".join(plan["risks"])),
              f"<b>Бюджет первого месяца:</b> {e(plan['budget'])}", "", _origin_line(item),
              "<i>Цены и цифры оценочные, проверьте их до трат. Это не финансовый совет.</i>"]
    return "\n".join(lines)


def format_plan(item, idea, data: dict) -> str:
    """План запуска от агента 4 для Telegram. data - сохранённый launch.dump(): план и источники. Укладывается в лимит."""
    plan = data["plan"]
    sources = {s["id"]: s for s in data.get("sources", [])}
    for tasks_n, comps_n in ((5, 4), (3, 3), (2, 1), (1, 0)):
        text = _plan_text(item, idea, plan, sources, tasks_n, comps_n)
        if len(text) <= MAX_LEN:
            return text
    return text[: MAX_LEN - 1] + "…"


def format_fit_only(item, idea, verdict: dict, note: str = "") -> str:
    """Короткое сообщение с оценкой «подходит ли мне»: если глубокий анализ не удался или не нужен."""
    e = html.escape
    lines = [
        f"💡 <b>{e(idea['niche'])}</b>",
        _fit_line(verdict, idea),
    ]
    if note:
        lines.append(f"<i>{e(note)}</i>")
    lines += [
        *_adapted_lines(verdict),
        "",
        f"<b>Итог:</b> {e(verdict.get('why', ''))}",
        f"<b>Навыки:</b> {e(verdict.get('skills', ''))}",
        f"<b>Деньги:</b> {e(verdict.get('money', ''))}",
        f"<b>Время:</b> {e(verdict.get('time', ''))}",
        f"<b>Для вашего региона:</b> {e(verdict.get('local', ''))}",
        "",
        _origin_line(item),
        f"<i>{e(DISCLAIMER)}</i>",
    ]
    return "\n".join(lines)[:MAX_LEN]


def format_digest(evaluated: int, rows: list) -> str:
    """Сводка «за период ни одна идея не прошла»: чтобы воронка не молчала и было видно, что она работает.

    rows - лучшие из отсеянных идей (строки из базы с сохранённым вердиктом агента 2).
    """
    e = html.escape
    head = [f"📋 <b>Итоги за сутки</b>: оценено идей {evaluated}, ни одна не прошла ваши фильтры.", "",
            "<b>Лучшие из отсеянных:</b>"]
    tail = ["", f"<i>Чтобы получать больше отчётов, снизьте MIN_FIT в config.py (сейчас {config.MIN_FIT}) "
                "или уточните profile.md.</i>"]
    blocks = []
    for row in rows:
        verdict = json.loads(row["verdict"]) if row.get("verdict") else {}
        block = f"• <b>{e(row['niche'])}</b>: {float(row['fit'] or 0):.0%}. {e(verdict.get('why', ''))}"
        if has_adaptation(verdict.get("adapted")):
            block += f"\n   Облегчённая версия: {e(verdict['adapted'])}"
        blocks.append(block)
    while True:
        text = "\n".join(head + blocks + tail)
        if len(text) <= MAX_LEN or not blocks:
            return text[:MAX_LEN]
        blocks.pop()                                   # не влезает в Telegram: убираем худшую
