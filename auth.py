"""Вход по паролю для сайта и API.

Пароль задаётся переменной ACCESS_PASSWORD в .env. Если она пуста, вход не требуется: так удобно, пока сайт открыт только на этом
компьютере. В Docker пароль обязателен (compose не запустится без него).

Как это устроено:
- после правильного пароля сервер выдаёт подписанный токен в cookie: HttpOnly (скрипты страницы его не видят),
  SameSite=Strict (чужие сайты не могут отправить его от вашего имени), Secure при HTTPS;
- токен подписан HMAC-SHA256 ключом из секрета сервера и пароля: смена пароля сразу отзывает все сессии;
- пароль сравнивается за постоянное время; после нескольких неудач вход временно блокируется (защита от подбора);
- сам пароль и токены нигде не пишутся в лог.
"""
import hashlib
import hmac
import os
import secrets
import time
from http.cookies import SimpleCookie
from pathlib import Path

COOKIE = "nexus_session"
TTL_SECONDS = 7 * 24 * 3600
MAX_FAILS = 5              # неудач с одного адреса за окно
MAX_FAILS_GLOBAL = 30      # неудач суммарно (защита от подбора с разных адресов)
WINDOW_SECONDS = 300


class Auth:
    def __init__(self, password: str | None, secret_path: str | Path | None = None, now=time.time):
        self.password = password or ""
        self.required = bool(self.password)
        self.now = now
        secret = os.environ.get("SESSION_SECRET") or self._file_secret(secret_path)
        self._key = hashlib.sha256(f"{secret}|{self.password}".encode()).digest()
        self._fails: dict[str, list[float]] = {}

    @staticmethod
    def _file_secret(path) -> str:
        """Секрет сессий лежит в файле рядом с базой (права только владельцу) и переживает перезапуск."""
        if not path:
            return secrets.token_hex(32)               # без файла: секрет живёт до перезапуска процесса
        p = Path(path)
        try:
            if p.exists():
                text = p.read_text(encoding="utf-8").strip()
                if len(text) >= 32:
                    return text
            token = secrets.token_hex(32)
            p.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(token)
            return token
        except OSError:
            return secrets.token_hex(32)

    # ---- пароль и токены
    def check_password(self, given: str) -> bool:
        a = hashlib.sha256((given or "").encode()).digest()
        b = hashlib.sha256(self.password.encode()).digest()
        return self.required and hmac.compare_digest(a, b)

    def make_token(self) -> str:
        exp = int(self.now() + TTL_SECONDS)
        return f"v1.{exp}.{hmac.new(self._key, str(exp).encode(), hashlib.sha256).hexdigest()}"

    def verify(self, token: str | None) -> bool:
        try:
            ver, exp, sig = (token or "").split(".")
            good = hmac.new(self._key, exp.encode(), hashlib.sha256).hexdigest()
            return ver == "v1" and hmac.compare_digest(sig, good) and int(exp) > self.now()
        except ValueError:
            return False

    def is_authed(self, cookie_header: str | None) -> bool:
        if not self.required:
            return True
        try:
            jar = SimpleCookie(cookie_header or "")
        except Exception:  # noqa: BLE001 - битый заголовок Cookie = не вошёл
            return False
        morsel = jar.get(COOKIE)
        return bool(morsel) and self.verify(morsel.value)

    def set_cookie(self, token: str, secure: bool) -> str:
        return f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={TTL_SECONDS}" + ("; Secure" if secure else "")

    def clear_cookie(self, secure: bool) -> str:
        return f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0" + ("; Secure" if secure else "")

    # ---- защита от подбора
    def _recent(self, who: str) -> list[float]:
        t = self.now()
        recent = [x for x in self._fails.get(who, []) if t - x < WINDOW_SECONDS]
        self._fails[who] = recent
        return recent

    def retry_after(self, who: str) -> int:
        """Сколько секунд ещё нельзя пробовать вход (0 - можно)."""
        for key, limit in ((who, MAX_FAILS), ("*", MAX_FAILS_GLOBAL)):
            recent = self._recent(key)
            if len(recent) >= limit:
                return int(WINDOW_SECONDS - (self.now() - recent[0])) + 1
        return 0

    def record_failure(self, who: str):
        for key in (who, "*"):
            self._recent(key).append(self.now())

    def record_success(self, who: str):
        self._fails.pop(who, None)
