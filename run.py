"""Цикл: каждые N минут собираем новое, отдаём нейронке, интересное шлём в Telegram.

    python run.py            # работает постоянно, цикл раз в 5 минут
    python run.py --once     # один цикл и выход (удобно для планировщика задач)

Три агента (этапы 2 и 3 включаются, когда заполнен profile.md):
    1. анализ материалов: находит идеи заработка;
    2. подходит ли идея лично вам (навыки, деньги, время, ваш регион);
    3. глубокий анализ выбранных идей: как реализовать, реальные кейсы.
Без профиля идеи этапа 1 приходят сразу, как раньше.

Токен бота и chat_id - в файле .env рядом со скриптом (см. .env.example).
"""
import argparse
import inspect
import json
import logging
import logging.handlers
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

import analyze
import backup
import collect
import config
import deep
import feedback
import fit
import launch
import llm
import notify
import reports
import routes
import skills
import tgapi
import userprofile
from storage import Storage
from util import RedactingFormatter, redact

log = logging.getLogger("run")
BASE_DIR = Path(__file__).resolve().parent


@dataclass
class TickResult:
    collected: int = 0
    new: int = 0
    analysed: int = 0
    ideas: int = 0
    sent: int = 0
    failed: int = 0
    queued: int = 0      # идей передано агенту 2
    fit_ok: int = 0      # идей, которые подходят вам и идут в глубокий анализ
    reports: int = 0     # отправлено глубоких отчётов


class Runner:
    """Один цикл = сбор -> анализ -> (подходит ли мне -> глубокий анализ) -> Telegram.

    Ошибки одного шага не роняют остальные.
    """

    def __init__(self, session, storage, ask=None, send=None, sleep=time.sleep, profile=None, now=None,
                 telegram=None):
        self.session = session
        self.storage = storage
        self.ask = ask
        self.send = send or notify.send
        self.telegram = telegram or tgapi   # приём нажатий кнопок и команд (в тестах подменяется)
        self._buttons_supported = "buttons" in inspect.signature(self.send).parameters
        self.sleep = sleep
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.profile = profile            # текст profile.md или None (тогда этапы 2-3 выключены)
        self.tick_no = 0
        self.routes = routes.Routes()      # схема связей между этапами; обновляется в начале каждого цикла
        self._routes_seen = None
        self._beat_at = 0.0               # когда в последний раз писали сигнал «агент жив»
        self._backup_retry_at = 0.0       # после сбоя копии повторяем не чаще раза в час
        self.attempts = {}  # id материала -> сколько раз не удалось (хранится, пока работает процесс)

    def tick(self) -> TickResult:
        res = TickResult()
        self._load_routes()
        self.process_background()          # идеи, смахнутые влево, и скиллы не ждут конца сбора и анализа
        # Hacker News - в каждом цикле, медленные источники (dev.to, RSS/Reddit) - реже
        use_rss = self.tick_no % config.RSS_EVERY_N_TICKS == 0
        self.tick_no += 1

        try:
            collected, new = collect.collect_new(
                self.session, self.storage, config.LOOKBACK_HOURS, use_rss=use_rss
            )
            res.collected, res.new = len(collected), len(new)
        except Exception as exc:  # noqa: BLE001 - сбой сбора не мешает разобрать накопленное
            log.error("сбор не удался: %s", redact(f"{type(exc).__name__}: {exc}")[:200])

        pending = self.storage.unsent(config.ANALYZE_MAX_PER_TICK)
        if not self.routes.has("collector", "analyst"):
            log.info("Собрано %d, новых %d. Агент 1 отключён в схеме связей: материалы копятся.", res.collected, res.new)
        elif pending:
            self._stage1(pending, res)
        else:
            log.info("Собрано %d, новых %d. Анализировать нечего.", res.collected, res.new)

        if self.profile:
            # очередь идей обрабатывается и тогда, когда новых материалов нет; этапы без входящей связи пропускаются
            r = self.routes
            enabled = [(self._stage2, r.has("analyst", "fit")),
                       (self._stage3, r.has("fit", "researcher") or r.has("analyst", "researcher")),
                       (self._digest, r.has("analyst", "fit"))]
            for stage in (st for st, on in enabled if on):
                try:
                    stage(res)
                except Exception as exc:  # noqa: BLE001
                    log.error("%s не удался: %s", stage.__name__, redact(f"{type(exc).__name__}: {exc}")[:200])
        try:
            self._poll(0)                  # принять уже нажатые кнопки и команды, не дожидаясь паузы между циклами
        except Exception as exc:  # noqa: BLE001
            log.error("приём ответов из Telegram не удался: %s", type(exc).__name__)
        self.process_background()
        return res

    def _load_routes(self):
        """Схема связей из базы (её меняют на сайте). Сбой чтения не должен останавливать воронку: остаётся прежняя схема."""
        try:
            self.routes = routes.load(self.storage)
        except Exception as exc:  # noqa: BLE001
            log.error("схема связей не прочитана, остаётся прежняя: %s", type(exc).__name__)
            return
        desc = self.routes.describe()
        if desc != self._routes_seen:
            self._routes_seen = desc
            log.info("Схема связей%s: %s", " (изменена на сайте)" if self.routes.custom else " (стандартная)", desc)

    # --- Агент 4: идеи, смахнутые влево на сайте -------------------------------------------------

    def _beat(self):
        """Сигнал «агент жив» (не чаще раза в 30 секунд): по нему сайт показывает, что агент работает, а Docker проверяет здоровье."""
        if time.monotonic() - self._beat_at >= 30:
            self._beat_at = time.monotonic()
            self.storage.meta_set("heartbeat", self.now().isoformat())

    def maybe_backup(self):
        """Раз в BACKUP_EVERY_HOURS кладёт проверенную копию seen.db в BACKUP_DIR."""
        if not config.BACKUP_EVERY_HOURS or time.monotonic() < self._backup_retry_at:
            return
        now = self.now()
        last = self.storage.meta_get("last_backup")
        if last and now - datetime.fromisoformat(last) < timedelta(hours=config.BACKUP_EVERY_HOURS):
            return
        try:
            path = backup.backup_db(self.storage.path, now=now)
        except Exception as exc:  # noqa: BLE001
            self._backup_retry_at = time.monotonic() + 3600
            log.error("резервная копия не удалась: %s", redact(f"{type(exc).__name__}: {exc}")[:200])
            return
        self.storage.meta_set("last_backup", now.isoformat())
        log.info("Резервная копия базы: %s", path.name)

    def process_background(self):
        """Фоновая работа между шагами: сигнал «жив», резервная копия, план запуска (агент 4) и скиллы. Сбой одного не мешает другому."""
        for job in (self._beat, self.maybe_backup, self.process_swipes, self.process_skills):
            try:
                job()
            except Exception as exc:  # noqa: BLE001
                log.error("%s: %s", job.__name__, redact(f"{type(exc).__name__}: {exc}")[:200])

    def process_skills(self, limit: int = 1) -> int:
        """Скиллы: запуски по расписанию, по готовому отчёту и вручную с сайта. Документы появляются на сайте и в папке."""
        return skills.process_runs(self.session, self.storage, ask=self.ask, limit=limit)

    def process_swipes(self, limit: int = 1) -> int:
        """Делает глубокий план запуска для идей, которые смахнули влево. Результат уходит в стопку «Анализ» на сайте.

        Вызывается и в конце цикла, и во время ожидания между циклами, поэтому план начинается через секунды после свайпа.
        Сбой одной идеи не роняет цикл: карточка получает состояние «сбой», на сайте её можно повторить.
        """
        done = 0
        while done < limit:
            try:
                row = self.storage.claim_deep_job()
            except Exception as exc:  # noqa: BLE001 - база занята: попробуем в следующий раз
                log.error("очередь планов запуска недоступна: %s", type(exc).__name__)
                return done
            if row is None:
                break
            done += 1
            item = self.storage.get_item(row["item_id"])
            log.info("Агент 4: план запуска для идеи «%s»", row["niche"])
            try:
                if item is None:
                    raise deep.DeepError("исходный материал не найден")
                verdict = json.loads(row["verdict"]) if row["verdict"] else {}
                report_data = json.loads(row["report"]) if row["report"] else None
                with llm.labelled("agent4"):
                    plan, sources, queries = launch.research(
                        self.session, item, row, verdict, report_data, self.profile, ask=self.ask)
            except Exception as exc:  # noqa: BLE001 - DeepError и любые сбои поиска
                msg = redact(f"{type(exc).__name__}: {exc}")
                log.warning("Агент 4: не удалось: %s", msg[:200])
                self.storage.finish_deep_job(row["id"], launch.dump_error(msg), ok=False)
                continue
            dumped = launch.dump(plan, sources, queries)
            self.storage.finish_deep_job(row["id"], dumped, ok=True)
            log.info("Агент 4: план по идее «%s» готов", row["niche"])
            try:                       # копия плана в Telegram; сбой отправки карточку не портит: план есть на сайте
                if self._send(reports.format_plan(item, row, json.loads(dumped))):
                    log.info("Агент 4: план по идее «%s» отправлен в Telegram", row["niche"])
                else:
                    log.warning("Агент 4: план по идее «%s» не отправлен в Telegram (он есть на сайте)", row["niche"])
            except Exception as exc:  # noqa: BLE001
                log.error("план не отправлен в Telegram: %s", redact(f"{type(exc).__name__}: {exc}")[:200])
        return done

    # --- Обратная связь из Telegram ---------------------------------------------------------------

    def _send(self, text, buttons=None):
        """Отправка с кнопками. Отправитель без поддержки кнопок (например, в тестах) получает просто текст."""
        if buttons and self._buttons_supported:
            return self.send(text, buttons=buttons)
        return self.send(text)

    def _poll(self, timeout: int = 0) -> bool:
        """Забирает нажатия кнопок и команды. timeout > 0 - долгий опрос. False - Telegram не настроен или сбой."""
        if not self.telegram.configured():
            return False
        offset = int(self.storage.meta_get("tg_offset") or 0)
        updates = self.telegram.get_updates(offset, timeout)
        if updates is None:
            return False
        if updates:
            feedback.process_updates(updates, self.storage, self.telegram)
            self.storage.meta_set("tg_offset", str(max(u["update_id"] for u in updates) + 1))
        return True

    def wait(self, seconds: float):
        """Пауза между циклами. Если Telegram настроен, всё это время принимаем ваши нажатия (долгий опрос),
        поэтому кнопки отвечают сразу, а не раз в 5 минут. Между опросами берём в работу идеи, смахнутые влево на сайте."""
        end = time.monotonic() + seconds
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return
            self.process_background()
            left = end - time.monotonic()
            if left <= 0:
                return
            if not self.telegram.configured():
                time.sleep(min(left, config.SWIPE_CHECK_SECONDS))
                continue
            try:
                ok = self._poll(timeout=min(25, max(1, int(left))))
            except Exception as exc:  # noqa: BLE001
                log.error("приём ответов из Telegram не удался: %s", type(exc).__name__)
                ok = False
            if not ok:                     # сбой или чужой webhook: не крутимся вхолостую
                time.sleep(min(10, max(0.0, end - time.monotonic())))

    # --- Этап 1: идеи из материалов ------------------------------------------------------------

    def _stage1(self, pending, res):
        funnel = bool(self.profile)
        with llm.labelled("agent1"):
            analysis = analyze.analyze(pending, ask=self.ask, solo=funnel and config.FUNNEL_PREFER_SOLO)
        res.analysed, res.ideas = len(analysis.processed), len(analysis.ideas)

        # В воронке порог ниже: идеи всё равно пройдут оценку «подходит ли вам», а ложный отсев на первом шаге
        # необратим и никому не виден. Без воронки идеи рассылаются сразу, поэтому порог строже.
        threshold = config.FUNNEL_MIN_CREDIBILITY if funnel else config.MIN_CREDIBILITY
        strong = sorted(
            (p for p in analysis.ideas if p[1].credibility >= threshold),
            key=lambda p: -p[1].credibility,
        )
        send_failed = set()
        if self.profile:
            # Куда идёт результат агента 1, решает схема связей. Обычно - агенту 2 (подходит ли вам), наружу уйдёт только итог.
            r = self.routes
            to_fit, to_deep, to_courier = r.has("analyst", "fit"), r.has("analyst", "researcher"), r.has("analyst", "courier")
            direct = []
            for item, idea in strong:
                data = idea.model_dump(exclude={"post"})
                if to_fit:
                    status, verdict = "new", None
                elif to_deep:        # агента 2 в схеме нет: сразу в глубокий анализ, без оценки «подходит ли вам»
                    status, verdict = "fit_ok", json.dumps(fit.bypass_verdict(), ensure_ascii=False)
                else:                # дальше идти некому: идея хранится и ждёт, пока появится связь
                    status, verdict = "new", None
                if self.storage.add_idea(item.id, data, status=status, verdict=verdict):
                    res.queued += 1
                if to_courier:
                    direct.append((item, idea))
            for n, (item, idea) in enumerate(direct[: config.MAX_MESSAGES_PER_TICK]):   # связь «агент 1 -> курьер»
                if n:
                    self.sleep(1)
                if self.send(notify.format_idea(item, idea)):
                    res.sent += 1
                else:
                    send_failed.add(item.id)
        else:
            for n, (item, idea) in enumerate(strong[: config.MAX_MESSAGES_PER_TICK]):
                if n:
                    self.sleep(1)  # Telegram: не чаще одного сообщения в секунду в один чат
                if self.send(notify.format_idea(item, idea)):
                    res.sent += 1
                else:
                    send_failed.add(item.id)
            if len(strong) > config.MAX_MESSAGES_PER_TICK:
                log.info("Сильных идей %d, отправлено %d (лимит за цикл)", len(strong), res.sent)

        done = [it.id for it in analysis.processed if it.id not in send_failed]
        self.storage.mark_sent(done)
        for item_id in done:
            self.attempts.pop(item_id, None)

        failed = analysis.failed + [it for it in analysis.processed if it.id in send_failed]
        res.failed = len(failed)
        self._count_failures(failed)

        log.info(
            "Собрано %d, новых %d | проанализировано %d, идей %d, отправлено %d, в очередь агенту 2: %d, сбоев %d",
            res.collected, res.new, res.analysed, res.ideas, res.sent, res.queued, res.failed,
        )

    def _count_failures(self, failed):
        """Материалы с неудачей повторяются в следующем цикле, но не бесконечно."""
        give_up = []
        for it in failed:
            self.attempts[it.id] = self.attempts.get(it.id, 0) + 1
            if self.attempts[it.id] >= config.MAX_ATTEMPTS:
                give_up.append(it.id)
                self.attempts.pop(it.id, None)
        if give_up:
            self.storage.mark_sent(give_up)
            log.warning("Пропускаю %d материалов после %d неудачных попыток", len(give_up), config.MAX_ATTEMPTS)

    # --- Этап 2: подходит ли идея мне ------------------------------------------------------------

    def _stage2(self, res):
        rows = self.storage.ideas_with_status("new", config.FIT_BATCH)
        if not rows:
            return
        entries = [(row, self.storage.get_item(row["item_id"])) for row in rows]
        with llm.labelled("agent2"):
            result = fit.evaluate(entries, self.profile, ask=self.ask)
        for (row, item) in entries:
            verdict = result.verdicts.get(row["id"])
            if verdict is None:
                self._idea_failed(row, "failed")
                continue
            # решает лучшая из оценок: сама идея или её облегчённая версия под вас
            go_deep = verdict.decision == "deep" and verdict.best_fit >= config.MIN_FIT
            self.storage.update_idea(
                row["id"], status="fit_ok" if go_deep else "fit_skip", fit=verdict.best_fit,
                verdict=json.dumps(verdict.model_dump(), ensure_ascii=False),
            )
            if go_deep:
                res.fit_ok += 1
                if self.routes.has("fit", "courier") and item is not None:     # связь «агент 2 -> курьер»: оценка уходит в Telegram
                    self._send(reports.format_fit_only(item, row, verdict.model_dump(), note="Подходит вам"),
                               buttons=feedback.skipped_buttons(row["id"]))
            elif config.NOTIFY_SKIPPED and item is not None:
                self._send(reports.format_fit_only(item, row, verdict.model_dump(), note="Не подходит вам, анализ не нужен"),
                           buttons=feedback.skipped_buttons(row["id"]))
        log.info("Агент 2: оценено идей %d, пойдут в глубокий анализ %d", len(entries) - len(result.failed), res.fit_ok)

    # --- Этап 3: глубокий анализ и отчёт ------------------------------------------------------------

    def _stage3(self, res):
        # Сначала отчёты, которые уже готовы, но не дошли до Telegram
        for row in self.storage.ideas_with_status("report_ready", 3):
            self._deliver(row, res)

        for row in self._deep_queue():
            item = self.storage.get_item(row["item_id"])
            verdict = json.loads(row["verdict"])
            if item is None:
                self.storage.update_idea(row["id"], status="failed")
                continue
            log.info("Агент 3: глубокий анализ идеи «%s» (подходит на %.0f%%)", row["niche"], 100 * (row["fit"] or 0))
            try:
                with llm.labelled("agent3"):
                    report, sources, queries = deep.research(self.session, item, row, verdict, self.profile, ask=self.ask)
            except Exception as exc:  # noqa: BLE001 - DeepError и любые сбои поиска
                log.warning("Агент 3: не удалось: %s", redact(f"{type(exc).__name__}: {exc}")[:200])
                if self._idea_failed(row, "failed"):   # попытки кончились: отдаём хотя бы оценку агента 2
                    self._send(reports.format_fit_only(item, row, verdict, note="Глубокий анализ не удался"),
                               buttons=feedback.report_buttons(row["id"]))
                continue
            self.storage.update_idea(row["id"], status="report_ready", report=deep.dump(report, sources, queries))
            row = next(r for r in self.storage.ideas_with_status("report_ready", 20) if r["id"] == row["id"])
            self._deliver(row, res)

    def _deep_queue(self):
        """Идеи в очередь агента 3. Берём только те, у кого есть входящая связь: от агента 2 (оценены) или от агента 1 (оценка пропущена)."""
        want_fit, want_direct = self.routes.has("fit", "researcher"), self.routes.has("analyst", "researcher")
        rows = self.storage.ideas_with_status("fit_ok", max(config.DEEP_MAX_PER_TICK * 10, 50), best_first=True)
        picked = [r for r in rows if (want_direct if '"bypassed"' in (r["verdict"] or "") else want_fit)]
        return picked[: config.DEEP_MAX_PER_TICK]

    def _deliver(self, row, res):
        item = self.storage.get_item(row["item_id"])
        if item is None:
            self.storage.update_idea(row["id"], status="failed")
            return
        to_telegram = self.routes.has("researcher", "courier")
        text = reports.format_report(item, row, json.loads(row["verdict"]), json.loads(row["report"])) if to_telegram else ""
        if not to_telegram or self._send(text, buttons=feedback.report_buttons(row["id"])):
            self.storage.update_idea(row["id"], status="reported")
            res.reports += 1
            log.info("Агент 3: отчёт по идее «%s» %s", row["niche"],
                     "отправлен" if to_telegram else "готов (связь с курьером отключена: в Telegram не отправлен, он есть на сайте)")
            try:
                skills.enqueue_after_report(self.storage, skills.load_all(), item, row)
            except Exception as exc:  # noqa: BLE001 - скиллы не должны ломать доставку отчётов
                log.error("скиллы после отчёта: %s", type(exc).__name__)
        else:
            self._idea_failed(row, "failed")

    # --- Сводка: чтобы воронка не молчала -------------------------------------------------------------

    def _digest(self, res):
        """Раз в DIGEST_HOURS: если за это время идеи оценивались, но ни одна не прошла, шлём сводку лучших отсеянных."""
        if not config.DIGEST_HOURS:
            return
        now = self.now()
        last = self.storage.meta_get("last_digest")
        if last is None:                       # первый запуск: просто заводим часы
            self.storage.meta_set("last_digest", now.isoformat())
            return
        if now - datetime.fromisoformat(last) < timedelta(hours=config.DIGEST_HOURS):
            return

        evaluated = [r for r in self.storage.ideas_created_since(last) if r["status"] != "new"]
        passed = [r for r in evaluated if r["status"] in ("fit_ok", "report_ready", "reported")]
        skipped = [r for r in evaluated if r["status"] == "fit_skip"]   # уже по убыванию оценки
        if passed or not skipped:              # отчёты уже приходили или оценивать было нечего: сводка не нужна
            self.storage.meta_set("last_digest", now.isoformat())
            return
        top = skipped[: config.DIGEST_TOP]
        if self._send(reports.format_digest(len(evaluated), top), buttons=feedback.digest_buttons(top)):
            self.storage.meta_set("last_digest", now.isoformat())     # при сбое отправки повторим в следующем цикле
            log.info("Сводка отправлена: оценено %d, подошло 0", len(evaluated))

    def _idea_failed(self, row, give_up_status) -> bool:
        """Неудача по идее: повтор в следующем цикле, после MAX_ATTEMPTS - статус give_up_status. True = сдались."""
        if self.storage.bump_idea_attempts(row["id"]) >= config.MAX_ATTEMPTS:
            self.storage.update_idea(row["id"], status=give_up_status)
            log.warning("Идея «%s»: после %d неудач пропускаю", row["niche"], config.MAX_ATTEMPTS)
            return True
        return False


def setup_logging():
    fmt = RedactingFormatter("%(asctime)s %(message)s", "%H:%M:%S")
    handlers = [logging.StreamHandler()]
    if config.LOG_FILE:
        path = Path(config.LOG_FILE)
        path = path if path.is_absolute() else BASE_DIR / path
        handlers.append(logging.handlers.RotatingFileHandler(
            path, maxBytes=1_000_000, backupCount=3, encoding="utf-8"))
    root = logging.getLogger()
    for old in list(root.handlers):
        root.removeHandler(old)
    for h in handlers:
        h.setFormatter(fmt)
        root.addHandler(h)
    root.setLevel(logging.INFO)
    # httpx2/httpcore2 - HTTP-клиент SDK Anthropic: без этого в консоль летят строки "HTTP Request: POST ..."
    for noisy in ("urllib3", "httpx", "httpcore", "httpx2", "httpcore2", "anthropic", "g4f", "trafilatura",
                  "htmldate", "charset_normalizer"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Цикл: сбор -> нейронка -> Telegram")
    ap.add_argument("--once", action="store_true", help="один цикл и выход")
    ap.add_argument("--interval", type=float, default=config.LOOP_INTERVAL_MINUTES,
                    help="минут между циклами")
    ap.add_argument("--provider", choices=("auto", "g4f", "anthropic"),
                    help="какая нейронка: g4f (бесплатно), anthropic (Claude) или auto "
                         "(Claude, при сбое g4f); перекрывает LLM_PROVIDER из .env")
    ap.add_argument("--reanalyze", type=float, metavar="ЧАСЫ",
                    help="снова пропустить через воронку материалы, загруженные за последние ЧАСЫ "
                         "(когда этапы 2-3 только включили, а новых материалов мало)")
    args = ap.parse_args(argv)

    # override=True: настройки проекта из .env главнее переменных, оставшихся в окружении. Иначе ключ
    # из .env мог бы уйти на чужой ANTHROPIC_BASE_URL из окружения (и наоборот).
    load_dotenv(BASE_DIR / ".env", override=True)
    if args.provider:
        os.environ["LLM_PROVIDER"] = args.provider
    setup_logging()

    db_path = Path(config.DB_PATH)
    db_path = db_path if db_path.is_absolute() else BASE_DIR / db_path  # не зависит от текущей папки
    profile_text = userprofile.load()
    storage = Storage(str(db_path))
    storage.requeue_stale_deep()
    llm.usage_sink = storage.add_usage          # учёт токенов по агентам для раздела «Аналитика»
    storage.requeue_stale_skill_runs()
    skills.seed_builtin()
    if args.reanalyze:
        log.info("Повторный анализ: возвращено в очередь материалов %d (за %g ч)",
                 storage.requeue_recent(args.reanalyze), args.reanalyze)
    runner = Runner(collect.make_session(), storage, profile=profile_text)

    try:
        provider = llm.describe()
    except llm.LLMError as exc:
        log.error("%s", exc)
        return 2
    log.info("Нейронка: %s | Telegram: %s | цикл каждые %g мин, медленные источники каждый %d-й цикл",
             provider, "настроен" if notify.configured() else "НЕ настроен (печатаю в консоль)",
             args.interval, config.RSS_EVERY_N_TICKS)
    if profile_text:
        log.info("Агенты 2-3 ВКЛЮЧЕНЫ: идеи сначала оцениваются на соответствие вам, потом идёт глубокий анализ")
    else:
        log.info("Агенты 2-3 выключены: заполните profile.md (слово ЗАПОЛНИТЕ), тогда включатся. "
                 "Пока идеи приходят сразу из этапа 1")

    try:
        while True:
            started = time.monotonic()
            try:
                runner.tick()
            except Exception as exc:  # noqa: BLE001 - цикл не должен умирать
                log.exception("цикл упал, продолжаю: %s", exc)
            if args.once:
                break
            runner.wait(max(1.0, args.interval * 60 - (time.monotonic() - started)))
    except KeyboardInterrupt:
        log.info("Остановлено")
    finally:
        runner.storage.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
