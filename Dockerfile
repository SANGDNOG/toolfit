FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src/ ./src/
RUN uv sync --locked --no-dev --no-editable
COPY data/ ./data/
RUN chmod -R a+rX /app/.venv /app/data

FROM python:3.12-slim
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=build /app/data /app/data

ENV DATA_DIR=/app/data
ENV HOST=0.0.0.0
ENV PORT=8000
EXPOSE 8000

USER 65532:65532
CMD ["/app/.venv/bin/toolfit"]
