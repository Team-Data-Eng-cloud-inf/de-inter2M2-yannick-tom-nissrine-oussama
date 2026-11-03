# The dbt runner (lesson 5), as an image. Build from the repository root:
#   docker build -f transform/Dockerfile -t <registry>/ytno-dbt:<tag> .
#
# Pinned at both ends: python:3.12.12-slim-bookworm, dbt-core==1.12.5,
# dbt-bigquery==1.12.1 (the versions of the course image), and dbt_utils from
# package-lock.yml, installed at build time so a run needs no network for it.
# Runs as a non-root user. Credentials are mounted at run time, never copied.

FROM python:3.12.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DBT_PROFILES_DIR=/app \
    DBT_SEND_ANONYMOUS_USAGE_STATS=false

RUN useradd --create-home --uid 10001 app \
 && pip install dbt-core==1.12.5 dbt-bigquery==1.12.1

WORKDIR /app
COPY transform/ /app/
RUN dbt deps && chown -R app:app /app

USER app
ENTRYPOINT ["dbt"]
CMD ["build"]
