# IFRI MentorLink — image de production (Phase 5)
# Socket.IO/Eventlet impose 1 worker gunicorn (comme sur Render).
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Au premier démarrage, les tables sont créées par create_app() (SQLite
# par défaut en local ; en production définir DATABASE_URL/DB_URL).
EXPOSE 8001

CMD ["sh", "-c", "gunicorn -k eventlet -w 1 -b 0.0.0.0:${PORT:-8001} wsgi:app"]
