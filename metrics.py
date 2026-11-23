"""Метрики качества воронки по вашим ответам в Telegram.

Что измеряем:
- точность отчётов: доля 👍 и 🚀 среди оценённых вами (👎 - промах);
- ошибки фильтра: сколько отсеянных идей вы отметили «стоило разобрать»;
- калибровку: выше ли оценка агента 2 у понравившихся идей, чем у отвергнутых;
- полезность источников: сколько идей и отчётов дал каждый и как вы их оценили.
Выводы - подсказки, пороги сами не меняются.
"""
import html

import config

POSITIVE = ("up", "work")
MIN_RATED = 5          # меньше оценок - выводов о пороге не делаем
MIN_SOURCE_RATED = 3   # меньше оценок по источнику - его не судим


def _avg(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def compute(storage) -> dict:
    ideas = storage.ideas_with_source()
    feedback = storage.latest_feedback()
    by_id = {i["id"]: i for i in ideas}

    reported = [i for i in ideas if i["status"] == "reported"]
    rated = [(by_id[idea_id], value) for idea_id, value in feedback.items()
             if idea_id in by_id and value in ("up", "down", "work")]
    liked = [i for i, v in rated if v in POSITIVE]
    disliked = [i for i, v in rated if v == "down"]
    misses = [by_id[idea_id] for idea_id, value in feedback.items() if idea_id in by_id and value == "miss"]
    skipped = [i for i in ideas if i["status"] == "fit_skip"]

    per_source = {}
    for item, value in rated:
        s = per_source.setdefault(item.get("source") or "?", {"up": 0, "down": 0})
        s["up" if value in POSITIVE else "down"] += 1

    return {
        "ideas": len(ideas),
        "evaluated": sum(1 for i in ideas if i["status"] != "new"),
        "passed": sum(1 for i in ideas if i["status"] in ("fit_ok", "report_ready", "reported")),
        "skipped": len(skipped),
        "reported": len(reported),
        "rated": len(rated),
        "liked": len(liked),
        "worked": sum(1 for _, v in rated if v == "work"),
        "disliked": len(disliked),
        "precision": len(liked) / len(rated) if rated else None,
        "misses": len(misses),
        "fit_liked": _avg(i["fit"] for i in liked),
        "fit_disliked": _avg(i["fit"] for i in disliked),
        "fit_missed": _avg(i["fit"] for i in misses),
        "per_source": per_source,
        "funnel": storage.source_funnel(),
        "min_fit": config.MIN_FIT,
    }


def advice(stats: dict) -> list:
    """Подсказки по порогам и источникам. Только при достаточном числе ваших оценок."""
    tips = []
    p, rated = stats["precision"], stats["rated"]
    if rated >= MIN_RATED and p is not None:
        if p < 0.4:
            tips.append(f"Точность отчётов {p:.0%}: фильтр пропускает лишнее, поднимите MIN_FIT выше {stats['min_fit']}.")
        elif p > 0.8 and stats["misses"] >= 2:
            tips.append("Отчёты почти всегда нравятся, а отсеянное вы отмечаете как нужное: фильтр строг, снизьте MIN_FIT.")
    if stats["misses"] >= 2 and (stats["fit_missed"] or 0) >= stats["min_fit"] - 0.15:
        tips.append(f"Отмеченные «стоило разобрать» имели оценку около {stats['fit_missed']:.2f}: порог можно снизить на 0.05-0.1.")
    fl, fd = stats["fit_liked"], stats["fit_disliked"]
    if fl is not None and fd is not None and stats["rated"] >= MIN_RATED and fl <= fd:
        tips.append("Оценка агента 2 не отличает понравившееся от отвергнутого: поменяйте промпт, а не порог.")
    for source, s in stats["per_source"].items():
        total = s["up"] + s["down"]
        if total >= MIN_SOURCE_RATED and s["up"] == 0:
            tips.append(f"Источник {source}: {total} оценок, все 👎. Кандидат на отключение.")
    if not tips and rated < MIN_RATED:
        tips.append(f"Пока мало оценок ({rated} из {MIN_RATED}): оценивайте отчёты кнопками, и здесь появятся выводы.")
    return tips


def format_stats(stats: dict) -> str:
    e = html.escape
    lines = ["📊 <b>Качество воронки</b>", ""]
    lines.append(f"Идей: {stats['ideas']}, оценено агентом 2: {stats['evaluated']}, "
                 f"прошло дальше: {stats['passed']}, отсеяно: {stats['skipped']}, отчётов отправлено: {stats['reported']}")
    if stats["rated"]:
        lines.append(f"Ваши оценки отчётов: 👍/🚀 {stats['liked']} (из них 🚀 {stats['worked']}), 👎 {stats['disliked']}. "
                     f"Точность: {stats['precision']:.0%}")
    else:
        lines.append("Оценок отчётов пока нет.")
    lines.append(f"Фильтр отрезал зря (вы отметили «стоило разобрать»): {stats['misses']}")
    if stats["fit_liked"] is not None and stats["fit_disliked"] is not None:
        lines.append(f"Средняя оценка агента 2: у понравившихся {stats['fit_liked']:.2f}, у отвергнутых {stats['fit_disliked']:.2f}")

    lines += ["", "<b>Источники</b> (материалов / идей / прошло / отчётов / 👍 👎)"]
    for row in stats["funnel"][:12]:
        s = stats["per_source"].get(row["source"], {"up": 0, "down": 0})
        lines.append(f"• {e(str(row['source'])[:30])}: {row['items']} / {row['ideas']} / {row['passed']} / "
                     f"{row['reported']} / {s['up']} {s['down']}")
    tips = advice(stats)
    if tips:
        lines += ["", "<b>Подсказки</b>"] + [f"• {e(t)}" for t in tips]
    text = "\n".join(lines)
    return text if len(text) <= 4000 else text[:3990].rsplit("\n", 1)[0]
