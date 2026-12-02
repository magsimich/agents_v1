"""Настройки сбора данных. Правь этот файл под себя."""
import os

LOOKBACK_HOURS = 48          # брать материалы не старше N часов
DB_PATH = os.getenv("DB_PATH", "seen.db")  # SQLite с уже виденными материалами (в Docker: /data/seen.db)
USER_AGENT = "income-agent/0.1 (personal research script)"

# --- Hacker News (Algolia API, без ключа) ---------------------------------
HN_QUERIES = [
    "MRR",
    "how I make money",
    "side project revenue",
    "bootstrapped profitable",
    "indie hacker",
    "made $",
    "revenue per month",
    "quit my job income",
]
HN_MIN_POINTS = 3           # отсекаем посты без отклика
# Запуски и вопросы сообщества тоже источник идей: тянем их по тегам, без поискового слова
HN_EXTRA_TAGS = ("show_hn", "ask_hn")
HN_TAG_MIN_POINTS = 5
HN_TAG_PER_QUERY = 50
HN_PER_QUERY = 40            # сколько постов брать на один запрос

# --- RSS-ленты (включая Reddit) --------------------------------------------
# filter=True: оставлять только материалы, где встречаются слова из KEYWORD_PATTERNS.
# Если какая-то лента не открывается, сборщик её пропустит и напишет в лог.
# У Indie Hackers нет официального RSS, поэтому его здесь нет: если найдёшь
# рабочую неофициальную ленту, добавь строку в том же формате.
# --- dev.to (публичный API статей, без ключа) --------------------------------
DEVTO_TAGS = ["saas", "startup", "indiehackers"]
DEVTO_PER_TAG = 30           # статей на тег за период LOOKBACK_HOURS

REQUEST_DELAY_SECONDS = 6    # пауза между лентами (Reddit отвечает 429 на частые запросы)
# Проверено вживую (публичные ленты, честный User-Agent). Reddit убран: RSS без авторизации отвечает 429/404,
# для него нужен официальный API (OAuth). Indie Hackers и BetaList ленты не отдают (404).
# Какие источники полезны, покажет /stats в Telegram: статистика ведётся по каждому источнику.
RSS_FEEDS = [
    # Русскоязычные: ваш рынок
    {"name": "Habr (все статьи)", "url": "https://habr.com/ru/rss/articles/?fl=ru&limit=50", "filter": True},
    {"name": "Habr (фриланс)", "url": "https://habr.com/ru/rss/hubs/freelance/articles/?fl=ru", "filter": False},
    {"name": "vc.ru", "url": "https://vc.ru/rss", "filter": True},
    # Истории про заработок и запуски
    {"name": "Medium side-hustle", "url": "https://medium.com/feed/tag/side-hustle", "filter": False},
    {"name": "Medium passive-income", "url": "https://medium.com/feed/tag/passive-income", "filter": False},
    {"name": "Medium indie-hacker", "url": "https://medium.com/feed/tag/indie-hacker", "filter": False},
    {"name": "Medium bootstrapping", "url": "https://medium.com/feed/tag/bootstrapping", "filter": False},
    {"name": "Product Hunt", "url": "https://www.producthunt.com/feed", "filter": False},
    {"name": "Mastodon #sidehustle", "url": "https://mastodon.social/tags/sidehustle.rss", "filter": False},
    {"name": "Mastodon #indiehackers", "url": "https://mastodon.social/tags/indiehackers.rss", "filter": False},
    {"name": "TechCrunch startups", "url": "https://techcrunch.com/category/startups/feed/", "filter": True},
    # Спрос: заказы на бирже (по одному заказу идей мало, включайте, если нужен сигнал спроса)
    # {"name": "FL.ru проекты", "url": "https://www.fl.ru/rss/all.xml", "filter": False},
]

# --- Stack Exchange (публичный API вопросов, без ключа) ------------------------
SE_SITES = ["money", "freelancing"]
SE_PER_SITE = 15

# Регулярки (без учёта регистра) для ленточного фильтра
KEYWORD_PATTERNS = [
    r"\bmrr\b",
    r"\barr\b",
    r"revenue",
    r"income",
    r"profit",
    r"\$\s?\d",
    r"\bearn",
    r"bootstrap",
    r"side (project|hustle)",
    r"monetiz",
    r"paying customers",
    r"заработ",
    r"доход",
    r"выручк",
    r"монетиз",
    r"подписк",
    r"пассивн",
    r"первы\w+ (клиент|продаж)",
]

# --- Полный текст статей (необязательно) -----------------------------------
FULLTEXT_MAX = 25            # максимум страниц за запуск
FULLTEXT_CHARS = 4000        # обрезаем текст до N символов
FULLTEXT_MIN_EXISTING = 300  # если текст уже длиннее, страницу не качаем
FULLTEXT_SKIP_HOSTS = (
    "news.ycombinator.com",
    "reddit.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "youtu.be",
)

# --- Цикл, анализ нейронкой, Telegram (python run.py) -----------------------
LOOP_INTERVAL_MINUTES = 5    # как часто запускать цикл
RSS_EVERY_N_TICKS = 6        # RSS/Reddit опрашиваем реже: каждый 6-й цикл (раз в 30 минут);
                             # Hacker News - в каждом цикле. Иначе Reddit отвечает 429
LOG_FILE = os.getenv("LOG_FILE", "run.log")  # лог цикла (рядом со скриптом); пусто - только консоль

LLM_PROVIDER = "auto"        # auto: Claude, если задан ANTHROPIC_API_KEY, иначе бесплатный g4f.
                             # Можно переопределить переменной LLM_PROVIDER: auto | g4f | anthropic
LLM_MODEL_CLAUDE = "claude-sonnet-5-5"   # переопределяется переменной LLM_MODEL
LLM_TIMEOUT_SECONDS = 90     # g4f медленный и нестабильный, поэтому таймаут большой
LLM_RETRIES = 2
LLM_RETRY_DELAY_SECONDS = 5

ANALYZE_BATCH = 10           # материалов в одном запросе к нейронке
ANALYZE_MAX_PER_TICK = 30    # потолок материалов за один цикл (остальные уйдут в следующем)
ANALYZE_TEXT_CHARS = 1200    # сколько символов текста материала отдавать нейронке
MAX_ATTEMPTS = 3             # после стольких неудач (LLM или Telegram) материал пропускается

# --- Этапы 2 и 3: подходит ли идея мне и глубокий анализ (нужен заполненный profile.md) ----
FUNNEL_MIN_CREDIBILITY = 0.4 # какие идеи этапа 1 идут агенту 2 (когда включена воронка); дальше они всё равно фильтруются
FUNNEL_PREFER_SOLO = True    # просить агента 1 искать то, что один человек потянет в свободное время и на малый бюджет
MIN_FIT = 0.45                # идея идёт в глубокий анализ, если подходит вам не ниже этого
FIT_BATCH = 8                # идей в одном запросе агента 2
FIT_SOURCE_CHARS = 600       # сколько символов исходного поста видит агент 2
DEEP_MAX_PER_TICK = 1        # глубоких анализов за цикл (каждый - минуты работы и несколько запросов)
SWIPE_CHECK_SECONDS = 10     # как часто между циклами проверять, не смахнули ли идею влево на сайте
SKILLS_DIR = os.getenv("SKILLS_DIR", "skills")      # папка скиллов (в Docker: /data/skills)
DOCS_DIR = os.getenv("DOCS_DIR", "documents")       # куда скиллы кладут созданные документы (в Docker: /data/documents)
SKILL_MAX_SECONDS = 300      # один запуск скилла не дольше
SKILL_RESULT_CHARS = 8000    # сколько символов ответа сайта/API нейронка видит за один шаг
SKILL_MAX_DOCS = 3           # документов за один запуск
SKILL_DOC_CHARS = 20000      # длина одного документа
BACKUP_DIR = os.getenv("BACKUP_DIR", "backups")       # резервные копии базы (в Docker: /data/backups)
BACKUP_EVERY_HOURS = 24      # как часто run.py делает копию seen.db (0 - не делать)
BACKUP_KEEP = 7              # сколько последних копий хранить
LAUNCH_QUERIES = 5           # сколько поисковых запросов строит агент 4 (план запуска по смахнутой влево идее)
DEEP_QUERIES = 4             # сколько поисковых запросов строит агент 3
DEEP_PAGES = 4               # сколько найденных страниц докачивать целиком
DEEP_COMMENTS = 6            # сколько комментариев HN брать как «живые» кейсы
DEEP_SOURCE_CHARS = 1500     # сколько символов каждого источника видит агент 3
DEEP_ORIGIN_CHARS = 3000     # то же для исходного поста
DIGEST_HOURS = 24            # раз в столько часов: если идеи оценивались, но ни одна не прошла, придёт сводка (0 - выкл.)
DIGEST_TOP = 3               # сколько лучших из отсеянных идей показывать в сводке
NOTIFY_SKIPPED = False       # слать ли в Telegram идеи, которые агент 2 отсеял (по умолчанию нет)

MIN_CREDIBILITY = 0.5        # присылать идеи с достоверностью не ниже
MAX_MESSAGES_PER_TICK = 5    # не больше стольких сообщений в Telegram за цикл
