ARG PYTHON_VERSION=3.14-slim

FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
ENV UV_PYTHON_DOWNLOADS=0

WORKDIR /app

COPY pyproject.toml uv.lock ./
COPY packages/core/ packages/core/
COPY packages/api/ packages/api/

# A file and not an ENV, because other images copy the package source from here.
ARG APP_VERSION
RUN if [ -n "$APP_VERSION" ]; then \
        echo "APP_VERSION = \"$APP_VERSION\"" > packages/core/src/core/version.py; \
    fi

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package shelly-manager-api

FROM python:${PYTHON_VERSION} AS runtime

RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*

RUN useradd -u 10001 -m app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/packages/core /app/packages/core
COPY --from=builder --chown=app:app /app/packages/api /app/packages/api

ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV HOST=0.0.0.0 PORT=8000 DEBUG=false
ENV SHELLY_DATA_DIR=/data SHELLY_FIRMWARE_DIR=/data/firmware

RUN mkdir -p /data/firmware && chown -R app:app /data

WORKDIR /app
USER app
EXPOSE 8000

CMD ["sh", "-c", "uvicorn api.main:app_factory --factory --host ${HOST} --port ${PORT} --log-level info"]
