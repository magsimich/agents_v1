"""Маленький HTTP-API для сайта: карточки идей и свайпы. Только стандартная библиотека, секретов не нужно.

    python api.py                 # http://127.0.0.1:8000  (API_HOST / API_PORT меняют адрес)

Сайт (папка dashboard) обращается к нему по /api/...: в разработке через прокси Vite, в Docker через nginx.
Сам API ничего не анализирует: свайп влево лишь ставит идею в очередь, а работу делает агент 4 в процессе run.py.

    GET  /api/health
    GET  /api/summary                      сколько карточек в каждой стопке
    GET  /api/cards?stack=inbox|deep|archive
    GET  /api/cards/<id>
    POST /api/cards/<id>/action            {"action": "deep" | "archive" | "restore" | "retry"}
    GET  /api/pipeline                     схема связей между этапами воронки (см. routes.py)
    POST /api/pipeline                     {"links": [["collector", "analyst"], ...]} или {"reset": true}
"""
import json
import logging
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import analytics
import auth
import config
import routes
import skills
from storage import Storage

log = logging.getLogger("api")
BASE_DIR = Path(__file__).resolve().parent
MAX_BODY = 4096
MAX_SKILL_BODY = 80_000          # загрузка скилла: до 20 000 символов, в UTF-8 это больше байт

_CARD_ROUTE = re.compile(r"^/api/cards/(\d+)(?:/(action))?$")
_SKILL_ROUTE = re.compile(r"^/api/skills/([a-z0-9][a-z0-9-]{1,39})(?:/(action))?$")
_DOC_ROUTE = re.compile(r"^/api/documents/(\d+)(?:/(action))?$")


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


def skill_json(s: "skills.Skill", db: Storage, stats: dict, detail: bool = False) -> dict:
    st = stats.get(s.name, {})
    runs = db.skill_runs(s.name, 10 if detail else 1)
    last = runs[0] if runs else None
    out = {
        "name": s.name, "title": s.title, "description": s.description, "tools": list(s.tools), "hosts": list(s.hosts),
        "trigger": s.trigger, "every_minutes": s.every_minutes, "after": s.after, "max_steps": s.max_steps,
        "enabled": skills.is_enabled(db, s),
        "stats": {"runs": st.get("runs", 0), "done": st.get("done", 0), "failed": st.get("failed", 0), "open": st.get("open", 0),
                  "running": st.get("running", 0), "docs": st.get("docs", 0), "last_finished": st.get("last_finished")},
        "last_run": ({k: last.get(k) for k in ("id", "status", "trigger", "summary", "error", "created_at", "started_at", "finished_at")}
                     if last else None),
    }
    if detail:
        out["body"] = s.body
        out["raw"] = s.raw
        out["runs"] = [{**{k: r.get(k) for k in ("id", "status", "trigger", "summary", "error", "created_at", "started_at", "finished_at")},
                        "log": _json(r.get("log")) or []} for r in runs]
    return out


def _remove_doc_file(rel: str):
    """Удаляет файл документа, только если он лежит внутри папки документов."""
    if not rel:
        return
    root = skills.docs_dir().resolve()
    p = (root / rel).resolve()
    if root in p.parents and p.is_file():
        p.unlink()
        try:
            p.parent.rmdir()           # пустую папку скилла убираем
        except OSError:
            pass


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
            if path == "/api/pipeline":
                if method == "GET":
                    return 200, routes.load(db).to_json()
                if method == "POST":
                    if (body or {}).get("reset") is True:
                        return 200, routes.reset(db).to_json()
                    try:
                        return 200, routes.save(db, (body or {}).get("links")).to_json()
                    except ValueError as exc:
                        return 400, {"error": str(exc)}
            return self._skills_and_docs(db, method, path, query, body)
        finally:
            db.close()


def _skills_and_docs(self, db: Storage, method: str, path: str, query: dict, body: dict | None):
    if path == "/api/analytics" and method == "GET":
        try:
            days = int((query.get("days") or ["30"])[0])
        except ValueError:
            return 400, {"error": "days: целое число дней"}
        return 200, analytics.compute(db, days)
    if path == "/api/skills" and method == "GET":
        stats = db.skill_stats()
        return 200, {"skills": [skill_json(s, db, stats) for s in skills.load_all().values()],
                     "limits": {"max_chars": skills.MAX_SKILL_CHARS, "tools": list(skills.ALL_TOOLS)}}
    if path == "/api/skills" and method == "POST":
        text = (body or {}).get("content")
        if not isinstance(text, str):
            return 400, {"error": "нужно поле content с текстом SKILL.md"}
        try:
            s = skills.install(text)
        except skills.SkillError as exc:
            return 400, {"error": str(exc)}
        return 200, skill_json(s, db, db.skill_stats(), detail=True)
    m = _SKILL_ROUTE.match(path)
    if m:
        name = m.group(1)
        loaded = skills.load_all()
        s = loaded.get(name)
        if method == "GET" and not m.group(2):
            return (200, skill_json(s, db, db.skill_stats(), detail=True)) if s else (404, {"error": "скилла нет"})
        if method == "POST" and m.group(2) == "action":
            action = (body or {}).get("action")
            if s is None:
                return 404, {"error": "скилла нет"}
            if action in ("enable", "disable"):
                skills.set_enabled(db, name, action == "enable")
                return 200, {"name": name, "enabled": action == "enable"}
            if action == "run":
                if db.has_open_skill_run(name):
                    return 409, {"error": "запуск уже в очереди или идёт"}
                task = (body or {}).get("input")
                task = task[:1500] if isinstance(task, str) else ""
                return 200, {"name": name, "run_id": db.enqueue_skill_run(name, "manual", task)}
            if action == "delete":
                skills.remove(name)
                return 200, {"name": name, "deleted": True}
            return 400, {"error": "action: enable | disable | run | delete"}
    if path == "/api/documents" and method == "GET":
        skill = (query.get("skill") or [None])[0]
        return 200, {"documents": db.documents(skill, 100)}
    m = _DOC_ROUTE.match(path)
    if m:
        doc_id = int(m.group(1))
        if method == "GET" and not m.group(2):
            doc = db.document(doc_id)
            return (200, {k: doc[k] for k in ("id", "skill", "run_id", "title", "markdown", "path", "created_at")}) if doc else (404, {"error": "документа нет"})
        if method == "POST" and m.group(2) == "action" and (body or {}).get("action") == "delete":
            rel = db.delete_document(doc_id)
            if rel is None:
                return 404, {"error": "документа нет"}
            _remove_doc_file(rel)
            return 200, {"id": doc_id, "deleted": True}
    return 404, {"error": "не найдено"}


Api._skills_and_docs = _skills_and_docs


def make_handler(api: Api, authn: "auth.Auth | None" = None):
    authn = authn or auth.Auth("")      # без пароля вход не требуется

    class Handler(BaseHTTPRequestHandler):
        server_version = "income-agent-api"

        def _send(self, code, obj, headers=()):
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            for k, v in headers:
                self.send_header(k, v)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'none'")
            self.send_header("Referrer-Policy", "no-referrer")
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
                if n < 0 or n > (MAX_SKILL_BODY if url.path == "/api/skills" else MAX_BODY):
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
            if url.path.startswith("/api/auth/"):
                return self._auth_route(method, url.path, body)
            if authn.required and url.path.startswith("/api/") and url.path != "/api/health" \
                    and not authn.is_authed(self.headers.get("Cookie")):
                return self._send(401, {"error": "нужен вход", "login": True})
            try:
                code, obj = api.route(method, url.path, parse_qs(url.query), body)
            except Exception:  # noqa: BLE001 - сайт получит 500, подробности в логе
                log.exception("ошибка в %s %s", method, url.path)
                code, obj = 500, {"error": "внутренняя ошибка"}
            self._send(code, obj)

        def _auth_route(self, method, path, body):
            secure = self.headers.get("X-Forwarded-Proto") == "https"
            cookie = self.headers.get("Cookie")
            who = re.sub(r"[^0-9a-fA-F:.]", "", (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0])[:45]
            if method == "GET" and path == "/api/auth/status":
                return self._send(200, {"required": authn.required, "authed": authn.is_authed(cookie)})
            if method == "GET" and path == "/api/auth/check":          # для auth_request в nginx
                ok = authn.is_authed(cookie)
                return self._send(200 if ok else 401, {"ok": ok})
            if method == "POST" and path == "/api/auth/login":
                if not authn.required:
                    return self._send(200, {"ok": True})
                wait = authn.retry_after(who)
                if wait:
                    return self._send(429, {"error": f"слишком много попыток, подождите {wait} с"}, [("Retry-After", str(wait))])
                given = (body or {}).get("password")
                if isinstance(given, str) and len(given) <= 200 and authn.check_password(given):
                    authn.record_success(who)
                    return self._send(200, {"ok": True}, [("Set-Cookie", authn.set_cookie(authn.make_token(), secure))])
                authn.record_failure(who)
                log.warning("неудачная попытка входа с %s", who or "?")
                return self._send(401, {"error": "неверный пароль"})
            if method == "POST" and path == "/api/auth/logout":
                return self._send(200, {"ok": True}, [("Set-Cookie", authn.clear_cookie(secure))])
            return self._send(404, {"error": "не найдено"})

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
    skills.seed_builtin()                               # встроенные примеры скиллов
    authn = auth.Auth(os.getenv("ACCESS_PASSWORD"), secret_path=db_path.parent / ".session_secret")
    if host not in ("127.0.0.1", "::1", "localhost") and not authn.required:
        log.error("API открыт для сети (API_HOST=%s), а ACCESS_PASSWORD не задан. Задайте пароль в .env: без него я не запускаюсь.", host)
        return 2
    if authn.required and len(authn.password) < 8:
        log.error("ACCESS_PASSWORD короче 8 символов: придумайте пароль подлиннее (лучше 16 и больше).")
        return 2
    log.info("вход по паролю: %s", "включён" if authn.required else "выключен (доступ только с этого компьютера)")
    server = ThreadingHTTPServer((host, port), make_handler(Api(str(db_path)), authn))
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
