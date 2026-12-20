FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY . .

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000

ENTRYPOINT ["./docker-entrypoint.sh"]
# --max-requests : un worker ne rend jamais la mémoire d'une grosse requête ; il est remplacé toutes les 500
# requêtes environ (le serveur n'a que 2 Go).
# Le journal d'accès donne la durée de chaque requête en millisecondes : c'est là qu'on lit les routes lentes.
# Un worker de huit threads : huit requêtes à la fois (une page en lance quatre ou cinq, et l'envoi d'un scan de
# l'hôtel des ventes n'occupe pas le serveur). Un seul worker parce que le serveur n'a qu'un processeur et que
# chaque worker garde sa copie de la fusion des instantanés (progress.latest_snapshots) : à deux, 250 à 280 Mo
# chacun (prod, 20 décembre). Pendant son remplacement, les requêtes attendent dans la file du processus maître.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "1", "--worker-class", "gthread", "--threads", "8", "--max-requests", "500", "--max-requests-jitter", "100", "--access-logfile", "-", "--access-logformat", "%(t)s %(h)s \"%(r)s\" %(s)s %(b)s o %(M)s ms"]
