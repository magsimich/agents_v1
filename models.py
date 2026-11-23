from dataclasses import asdict, dataclass

from util import make_id


@dataclass
class Item:
    """Единый формат материала из любого источника."""

    source: str                # "hn", "rss:Indie Hackers", ...
    title: str
    url: str
    text: str = ""
    score: int = 0             # очки/апвоуты, если источник их даёт
    comments: int = 0
    author: str = ""
    published: str = ""        # ISO 8601, UTC
    discussion: str = ""       # ссылка на обсуждение (например, ветка на HN)
    id: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = make_id(self.url or f"{self.source}:{self.title}")

    def to_dict(self):
        return asdict(self)
