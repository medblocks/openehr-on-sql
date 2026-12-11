# The web page for `ehrsql compile`, for Cloud Run. Build from the root of the repository:
#   docker build -f web/Dockerfile -t openehr-on-sql-web .

# 1. The specification, as an Antora site (antora-playbook.yml). Antora reads its content
# from a git repository, so the stage makes one of the files it needs.
FROM node:20-bookworm-slim AS spec
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN npm install -g @antora/cli@3.1 @antora/site-generator@3.1 asciidoctor-kroki@0.18
ENV NODE_PATH=/usr/local/lib/node_modules
WORKDIR /spec
COPY antora-playbook.yml ./
COPY supplemental-ui ./supplemental-ui
COPY docs ./docs
RUN git init -q && git add -A && git -c user.name=build -c user.email=build@localhost commit -qm spec \
    && antora antora-playbook.yml

# 2. Build the virtual environment with only the web group (no duckdb, psycopg, ibis, pyarrow, pandas, numpy)
# and the local package installed without extra dependencies.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --only-group web --no-cache
COPY src ./src
RUN uv pip install --python /app/.venv/bin/python --no-deps --no-cache .
COPY web ./web
RUN /app/.venv/bin/python -m compileall -q /app/web

# 3. Slim runtime image: no uv binary, no wheel cache, no CLI database stack.
FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/web /app/web
COPY --from=spec /spec/build/site /app/web/spec
COPY tests/templates /app/tests/templates

RUN useradd --system app
USER app
# Cloud Run sets PORT.
CMD ["sh", "-c", "exec /app/.venv/bin/uvicorn web.app:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
