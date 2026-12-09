"""Связи между этапами воронки: реальная схема передачи данных, а не картинка.

Пять этапов (ключи те же, что `real` у агентов на сцене сайта):

    collector  - сбор материалов (источников)
    analyst    - агент 1: идеи из материалов
    fit        - агент 2: подходит ли идея вам
    researcher - агент 3: глубокий анализ и отчёт
    courier    - доставка в Telegram

Связь «A -> B» значит «результат A передаётся в B». Стандартная схема - цепочка collector -> analyst -> fit -> researcher -> courier.
Менять можно так (разрешённые связи перечислены в ALLOWED; идти назад нельзя, поэтому цикла не бывает):

- нет collector -> analyst: агент 1 не работает, новые материалы копятся;
- нет analyst -> fit: агент 2 не работает. Если есть analyst -> researcher, идеи идут сразу в глубокий анализ без оценки «подходит ли вам»;
  если есть analyst -> courier, сильная идея уходит в Telegram сразу, как без профиля;
- нет fit -> researcher: подходящие идеи не уходят в глубокий анализ. Если есть fit -> courier, вы получаете в Telegram оценку агента 2;
- нет researcher -> courier: готовые отчёты не отправляются в Telegram, но остаются на сайте.

Без profile.md этапы 2-3 выключены, и из всей схемы работает только collector -> analyst.
Схема хранится в базе (таблица meta) и читается в начале каждого цикла: перезапуск агента не нужен.
"""
import json

NODES = ("collector", "analyst", "fit", "researcher", "courier")
DEFAULT = (("collector", "analyst"), ("analyst", "fit"), ("fit", "researcher"), ("researcher", "courier"))
ALLOWED = frozenset({
    ("collector", "analyst"),
    ("analyst", "fit"), ("analyst", "researcher"), ("analyst", "courier"),
    ("fit", "researcher"), ("fit", "courier"),
    ("researcher", "courier"),
})
META_KEY = "pipeline_routes"


def validate(raw) -> tuple:
    """Список пар [откуда, куда] -> кортеж проверенных связей. ValueError с понятным текстом, если что-то не так."""
    if not isinstance(raw, (list, tuple)) or len(raw) > len(ALLOWED):
        raise ValueError("links: список пар [откуда, куда]")
    out = []
    for pair in raw:
        if isinstance(pair, dict):
            pair = (pair.get("from"), pair.get("to"))
        if not (isinstance(pair, (list, tuple)) and len(pair) == 2 and all(isinstance(x, str) for x in pair)):
            raise ValueError("links: каждая связь - пара [откуда, куда]")
        edge = (pair[0], pair[1])
        if edge[0] not in NODES or edge[1] not in NODES:
            raise ValueError(f"неизвестный этап в связи {edge[0]} -> {edge[1]}")
        if edge not in ALLOWED:
            raise ValueError(f"связь {edge[0]} -> {edge[1]} невозможна: данные идут только вперёд по воронке")
        if edge not in out:
            out.append(edge)
    return tuple(out)


class Routes:
    """Текущая схема. has(a, b) - есть ли связь a -> b."""

    def __init__(self, edges=DEFAULT, custom: bool = False):
        self.edges = frozenset(edges)
        self.custom = custom

    def has(self, a: str, b: str) -> bool:
        return (a, b) in self.edges

    def to_json(self) -> dict:
        return {"links": [list(e) for e in self.ordered()], "custom": self.custom,
                "default": [list(e) for e in DEFAULT], "allowed": [list(e) for e in sorted(ALLOWED)]}

    def ordered(self):
        return [e for e in sorted(self.edges, key=lambda e: (NODES.index(e[0]), NODES.index(e[1])))]

    def describe(self) -> str:
        """Одна строка для журнала: что сейчас включено."""
        return ", ".join(f"{a}->{b}" for a, b in self.ordered()) or "связей нет"


def load(storage) -> Routes:
    """Схема из базы. Нет записи или она повреждена - стандартная цепочка (воронка не должна ломаться из-за мусора в базе)."""
    raw = storage.meta_get(META_KEY)
    if not raw:
        return Routes()
    try:
        return Routes(validate(json.loads(raw)), custom=True)
    except (ValueError, TypeError):
        return Routes()


def save(storage, links) -> Routes:
    edges = validate(links)
    storage.meta_set(META_KEY, json.dumps([list(e) for e in edges]))
    return Routes(edges, custom=True)


def reset(storage) -> Routes:
    storage.db.execute("DELETE FROM meta WHERE key = ?", (META_KEY,))
    storage.db.commit()
    return Routes()
