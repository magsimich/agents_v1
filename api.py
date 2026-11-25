"""Маленький HTTP-API для сайта: карточки идей и свайпы. Только стандартная библиотека, секретов не нужно.

    python api.py                 # http://127.0.0.1:8000  (API_HOST / API_PORT меняют адрес)

Сайт (папка dashboard) обращается к нему по /api/...: в разработке через прокси Vite, в Docker через nginx.
Сам API ничего не анализирует: свайп влево лишь ставит идею в очередь, а работу делает агент 4 в процессе run.py.

    GET  /api/health
    GET  /api/summary                      сколько карточек в каждой стопке
    GET  /api/cards?stack=inbox|deep|archive
    GET  /api/cards/<id>
    POST /api/cards/<id>/action            {"action": "deep" | "archive" | "restore" | "retry"}
"""
import json
import logging
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import config
from storage import Storage

log = logging.getLogger("api")
BASE_DIR = Path(__file__).resolve().parent
MAX_BODY = 4096

_CARD_ROUTE = re.compile(r"^/api/cards/(\d+)(?:/(action))?$")


def _json(text):
    """JSON из колонки базы или None, если там пусто или мусор."""
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _link(url):
    """Ссылки отдаём только http(s): всё остальное (javascript: и т.п.) выбрасываем."""
    return url if isinstance(url, str) and url.startswith(("http://", "https://")) else ""


def _sources(data):
    out = []
    for s in (data or {}).get("sources", []):
        if isinstance(s, dict):
            out.append({"id": s.get("id"), "kind": s.get("kind", ""), "title": str(s.get("title", ""))[:200],
                        "url": _link(s.get("url"))})
    return out


def card_json(row: dict, feedback: dict | None = None) -> dict:
    report = _json(row.get("report"))
    plan = _json(row.get("plan"))
    return {
        "id": row["id"],
        "niche": row.get("niche") or "",
        "method": row.get("method") or "",
        "income": row.get("income") or "",
        "credibility": row.get("credibility"),
        "fit": row.get("fit"),
        "takeaway": row.get("takeaway") or "",
        "state": row.get("swipe") or "inbox",
        "created_at": row.get("created_at"),
        "swiped_at": row.get("swiped_at"),
        "feedback": (feedback or {}).get(row["id"]),
        "source": {
            "kind": row.get("item_source") or "",
            "title": (row.get("item_title") or "")[:200],
            "url": _link(row.get("item_url")),
            "discussion": _link(row.get("item_discussion")),
        },
        "verdict": _json(row.get("verdict")),
        "report": {**report["report"], "sources": _sources(report)} if report and isinstance(report.get("report"), dict) else None,
        "plan": ({**plan["plan"], "sources": _sources(plan)} if plan and isinstance(plan.get("plan"), dict) else None),
        "error": plan.get("error") if plan else None,
    }


class Api:
    """Логика маршрутов без сети: route() возвращает (код ответа, объект для JSON)."""

    def __init__(self, db_path: str):
        self.db_path = db_path

    def route(self, method: str, path: str, query: dict, body: dict | None):
        db = Storage(self.db_path)
        try:
            if method == "GET" and path == "/api/health":
                return 200, {"ok": True}
            if method == "GET" and path == "/api/summary":
                return 200, db.card_counts()
            if method == "GET" and path == "/api/cards":
                stack = (query.get("stack") or ["inbox"])[0]
                try:
                    limit = max(1, min(100, int((query.get("limit") or ["50"])[0])))
                    rows = db.cards(stack, limit)
                except ValueError:
                    return 400, {"error": "неизвестная стопка или лимит"}
                fb = db.latest_feedback()
                return 200, {"stack": stack, "cards": [card_json(r, fb) for r in rows]}
            m = _CARD_ROUTE.match(path)
            if m:
                idea_id = int(m.group(1))
                if method == "GET" and not m.group(2):
                    row = db.card(idea_id)
                    if row is None or row["status"] != "reported":
                        return 404, {"error": "карточки нет"}
                    return 200, card_json(row, db.latest_feedback())
                if method == "POST" and m.group(2) == "action":
                    action = (body or {}).get("action")
                    if not isinstance(action, str):
                        return 400, {"error": "нужно поле action"}
                    try:
                        state = db.card_action(idea_id, action)
                    except ValueError as exc:
                        return (404 if "нет" in str(exc) else 400), {"error": str(exc)}
                    except LookupError as exc:
                        return 409, {"error": str(exc)}
                    return 200, {"id": idea_id, "state": state}
            return 404, {"error": "не найдено"}
        finally:
            db.close()


def make_handler(api: Api):
    class Handler(BaseHTTPRequestHandler):
        server_version = "income-agent-api"

        def _send(self, code, obj):
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _same_origin(self) -> bool:
            """Запись разрешена только со страницы с того же адреса: чужие сайты не смогут дёргать API."""
            origin = self.headers.get("Origin")
            if not origin:
                return True
            # за прокси (Vite, nginx) настоящий адрес страницы приходит в X-Forwarded-Host: чужой сайт задать
            # такой заголовок не может (это потребовало бы предварительного запроса, а CORS здесь выключен)
            hosts = {self.headers.get("Host", ""), self.headers.get("X-Forwarded-Host", "")} - {""}
            return urlsplit(origin).netloc in hosts

        def _handle(self, method):
            url = urlsplit(self.path)
            body = None
            if method == "POST":
                # тело читаем до любых отказов: иначе клиент, который ещё пишет запрос, получит сброс соединения
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = -1
                if n < 0 or n > MAX_BODY:
                    return self._send(413, {"error": "слишком большой запрос"})
                raw = self.rfile.read(n) if n else b""
                if not self._same_origin():
                    log.warning("запрос отклонён: Origin=%r Host=%r X-Forwarded-Host=%r", self.headers.get("Origin"),
                                self.headers.get("Host"), self.headers.get("X-Forwarded-Host"))
                    return self._send(403, {"error": "чужой источник запроса"})
                if "application/json" not in (self.headers.get("Content-Type") or ""):
                    return self._send(415, {"error": "нужен Content-Type: application/json"})
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    return self._send(400, {"error": "тело запроса не похоже на JSON"})
                if not isinstance(body, dict):
                    return self._send(400, {"error": "ожидался объект JSON"})
            try:
                code, obj = api.route(method, url.path, parse_qs(url.query), body)
            except Exception:  # noqa: BLE001 - сайт получит 500, подробности в логе
                log.exception("ошибка в %s %s", method, url.path)
                code, obj = 500, {"error": "внутренняя ошибка"}
            self._send(code, obj)

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def log_message(self, fmt, *args):
            log.info("%s %s", self.address_string(), fmt % args)

    return Handler


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s api %(message)s", datefmt="%H:%M:%S")
    db_path = Path(config.DB_PATH)
    db_path = db_path if db_path.is_absolute() else BASE_DIR / db_path
    host = os.getenv("API_HOST", "127.0.0.1")
    port = int(os.getenv("API_PORT", "8000"))
    Storage(str(db_path)).close()                       # создаёт таблицы, если базы ещё нет
    server = ThreadingHTTPServer((host, port), make_handler(Api(str(db_path))))
    log.info("слушаю http://%s:%d, база %s", host, port, db_path)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
