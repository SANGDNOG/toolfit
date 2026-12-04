# Docker Hub index digest for python:3.12.16-slim-trixie: sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base

FROM base AS build
WORKDIR /app
COPY vendor/ /vendor/
RUN python -m venv --without-pip /app/.venv \
    && python -m pip --python /app/.venv install --no-cache-dir --no-index \
        --find-links /vendor/wheels --requirement /vendor/requirements.txt

COPY pyproject.toml ./
COPY src/ ./src/
RUN python -m pip --python /app/.venv install --no-cache-dir --no-deps --no-index \
    --find-links /vendor/wheels .
COPY data/ ./data/
RUN chmod -R a+rX /app/.venv /app/data

FROM base
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=build /app/data /app/data

ENV DATA_DIR=/app/data
ENV HOST=0.0.0.0
ENV PORT=8000
EXPOSE 8000

USER 65532:65532
CMD ["/app/.venv/bin/toolfit"]
