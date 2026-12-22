FROM ghcr.io/astral-sh/uv:0.13.13 AS uv
FROM python:3.12-slim-bookworm

WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN --mount=from=uv,source=/uv,target=/bin/uv uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY migrations migrations
COPY tori tori

USER 10001:10001
CMD ["uvicorn", "tori.main:app", "--host", "0.0.0.0", "--forwarded-allow-ips", "*", "--no-access-log"]
