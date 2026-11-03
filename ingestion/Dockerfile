# The ingestion jobs (lesson 3), as one image. Build from the repository root:
#   docker build -f ingestion/Dockerfile -t <registry>/ytno-ingestion:<tag> .
#
# Pinned at both ends: the base image by its full version, every Python
# dependency by == in ingestion/requirements.txt. Runs as a non-root user.
# No credential is in the image (.dockerignore keeps .env out); they are given
# at run time: --env-file .env and the gcloud credentials mounted read-only.

FROM python:3.12.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd --create-home --uid 10001 app

WORKDIR /app
# Dependencies first: this layer is reused as long as requirements.txt is unchanged.
COPY ingestion/requirements.txt ingestion/requirements.txt
RUN pip install -r ingestion/requirements.txt

COPY ingestion/ ingestion/
RUN mkdir -p ingestion/state && chown app:app ingestion/state

USER app
ENTRYPOINT ["python"]
CMD ["ingestion/sync_postgres.py"]
