FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        curl \
        fonts-dejavu-core \
        libreoffice-core \
        libreoffice-impress \
        postgresql-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

RUN SECRET_KEY=build-only-placeholder \
    DJANGO_DEBUG=False \
    DB_NAME=tagad \
    DB_USER=tagad \
    DB_PASSWORD=build-only-placeholder \
    python manage.py collectstatic --noinput

RUN useradd --create-home --shell /bin/bash tagad \
    && mkdir -p /app/media /app/backups /app/logs /app/staticfiles \
    && chown -R tagad:tagad /app

USER tagad

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health/live/ || exit 1

CMD ["sh", "-c", "python manage.py migrate --noinput && exec daphne -b 0.0.0.0 -p 8000 --proxy-headers tagad.asgi:application"]
