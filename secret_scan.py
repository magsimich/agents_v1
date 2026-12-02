"""Поиск секретов в файлах проекта: ключи, токены бота, закрытые ключи, случайно добавленные .env и базы.

    python secret_scan.py             # все файлы, которые отслеживает git
    python secret_scan.py --staged    # только то, что сейчас собираются закоммитить (для pre-commit)

Код возврата 1, если что-то найдено. Само найденное значение не печатается целиком: только файл, строка и тип.
Тестовые файлы и .env.example проверяются на запрещённые имена файлов, но не на «ключи»: в них намеренно лежат фальшивые значения.
"""
import re
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

PATTERNS = [
    ("ключ нейронки (sk-...)", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("токен Telegram-бота", re.compile(r"(?<!\d)\d{8,10}:AA[A-Za-z0-9_\-]{30,}")),
    ("закрытый ключ", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("ключ AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("токен GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("пароль или ключ в коде", re.compile(r"""(?i)\b(?:password|passwd|secret|api[_-]?key|auth[_-]?token)\s*[:=]\s*["'][^"'\s$<{][^"'\s]{11,}["']""")),
]
# Такие файлы в репозитории быть не должны вообще
FORBIDDEN_NAMES = [re.compile(p) for p in (r"(^|/)\.env$", r"(^|/)\.env\.(?!example$)", r"\.db$", r"\.sqlite3?$", r"(^|/)profile\.md$",
                                           r"(^|/)id_(rsa|ed25519)$", r"\.pem$", r"(^|/)session_secret$", r"\.session_secret$")]
SKIP_CONTENT = re.compile(r"(^|/)(test_[^/]*\.py|conftest\.py|\.env\.example|package-lock\.json|uv\.lock|secret_scan\.py)$")
BINARY_SUFFIX = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".woff", ".woff2", ".ttf", ".db", ".zip", ".pdf"}
ALLOW_MARK = "nosecret"      # строку с этим словом в комментарии можно оставить (например, пример в документации)


def scan_text(text: str, name: str = "") -> list:
    found = []
    for n, line in enumerate(text.splitlines(), start=1):
        if ALLOW_MARK in line:
            continue
        for label, rx in PATTERNS:
            if rx.search(line):
                found.append((name, n, label))
    return found


def scan_paths(paths, root: Path = BASE_DIR) -> list:
    found = []
    for rel in paths:
        rel = rel.replace("\\", "/")
        for rx in FORBIDDEN_NAMES:
            if rx.search(rel):
                found.append((rel, 0, "файл, которого не должно быть в репозитории"))
                break
        p = root / rel
        if SKIP_CONTENT.search(rel) or p.suffix.lower() in BINARY_SUFFIX or not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found.extend(scan_text(text, rel))
    return found


def git_files(staged: bool) -> list:
    cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"] if staged else ["git", "ls-files"]
    out = subprocess.run(cmd, cwd=BASE_DIR, capture_output=True, text=True, check=True).stdout
    return [x for x in out.splitlines() if x.strip()]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        files = git_files("--staged" in argv)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("не удалось получить список файлов из git", file=sys.stderr)
        return 2
    found = scan_paths(files)
    for name, line, label in found:
        print(f"{name}{':' + str(line) if line else ''}: {label}")
    if found:
        print(f"Найдено проблем: {len(found)}. Уберите секреты (и перевыпустите ключи, если они уже попадали в чат или репозиторий).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
