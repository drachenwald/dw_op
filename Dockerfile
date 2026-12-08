# Production image for the Order of Precedence, run by dw-docker.
# The real config.py (database, users, Google key, crown emails/sheets) is not
# in this image: dw-docker mounts it over /app/config.py at runtime.
FROM python:3.13-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
# Install exactly what uv.lock says; fails if the lock is out of date.
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

COPY viewer.py auth.py config.py get_armorial.py ./
COPY templates/ templates/
COPY static/ static/

# Same uid as the DIS containers (10001), so one owner fits all secret files.
# static/images/arms is a volume, filled by get_armorial.py.
RUN groupadd -g 10001 op && useradd -M -u 10001 -g op op \
 && mkdir -p /app/static/images/arms && chown op:op /app/static/images/arms
USER op

EXPOSE 8000
# One worker: without a fixed SECRET_KEY each worker would get its own random
# session key. Threads handle concurrent requests. No control socket: the
# user has no home folder for it, and nothing here uses it.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8", "--no-control-socket", "viewer:app"]
