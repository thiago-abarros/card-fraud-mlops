FROM ghcr.io/astral-sh/uv:0.8.17 AS uv
FROM python:3.12-slim-bookworm AS base
COPY --from=uv /uv /usr/local/bin/
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy \
    PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONPATH=/app/src \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    MLFLOW_ENABLE_TELEMETRY=false PREFECT_SERVER_ANALYTICS_ENABLED=false
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

FROM base AS development
RUN apt-get update && apt-get install -y --no-install-recommends git curl make postgresql-client && rm -rf /var/lib/apt/lists/*
RUN uv sync --locked
CMD ["sleep", "infinity"]

FROM base AS runtime
COPY src/ src/
COPY sql/ sql/
COPY scripts/ scripts/
