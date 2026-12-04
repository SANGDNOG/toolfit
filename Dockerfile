# Docker Hub index digest for python:3.12.16-slim-trixie: sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

WORKDIR /app
COPY vendor/ /vendor/
COPY pyproject.toml ./
COPY src/ ./src/
COPY data/ ./data/
RUN python -m venv --without-pip /app/.venv \
    && python -m pip --python /app/.venv install --no-cache-dir --no-index \
        --find-links /vendor/wheels --requirement /vendor/requirements.txt \
    && python -m pip --python /app/.venv install --no-cache-dir --no-deps --no-index \
        --find-links /vendor/wheels . \
    && chmod -R a+rX /app \
    && rm -rf /vendor /app/src /app/pyproject.toml

ENV DATA_DIR=/app/data
EXPOSE 8000

USER 1000:1000
CMD ["/app/.venv/bin/toolfit"]
