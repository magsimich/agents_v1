# Образ агента: тот же образ запускает и сам цикл (run.py), и выгрузку статуса для панели (export_status.py).
FROM python:3.15-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    DB_PATH=/data/seen.db \
    STATUS_OUT=/data/status.json \
    LOG_FILE= \
    SKILLS_DIR=/data/skills \
    DOCS_DIR=/data/documents \
    BACKUP_DIR=/data/backups

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY *.py ./
COPY agent ./agent
COPY skills_builtin ./skills_builtin

# /data — единственное место, куда пишет контейнер (база, статус); подключается как том и переживает пересборку
RUN useradd --create-home --uid 1000 app && mkdir /data && chown app:app /data
USER app
VOLUME /data

CMD ["python", "run.py"]
