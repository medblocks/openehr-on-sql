# The web page for `ehrsql compile`, for Cloud Run. Build from the root of the repository:
#   docker build -f web/Dockerfile -t openehr-on-sql-web .
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --group web --no-install-project
COPY src ./src
COPY web ./web
COPY tests/templates ./tests/templates
RUN uv sync --locked --group web

RUN useradd --system app
USER app
# Cloud Run sets PORT.
CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn web.app:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
