# syntax=docker/dockerfile:1.7
# =============================================================================================
# Avanta · Airflow image (API server, scheduler, DAG processor and both Celery workers)
#
# Base: the official "slim" Airflow 3.4.1 image (Python 3.12, hardened Debian, non-root user
# 50000, dumb-init as PID 1). Only the required providers and the processing dependencies are
# added, installed with uv from uv.lock and validated against the official Airflow constraints
# file: if the lock drifts from the constraints, the build fails.
#
# The workers run this same image; only their queue and parameters are set in compose.
# =============================================================================================
# References pinned by digest (multi-platform index): the tag documents the version and the
# digest guarantees the build always starts from the same bytes.
ARG AIRFLOW_BASE_IMAGE=apache/airflow:slim-3.4.1-python3.12@sha256:905da62be50f8121ff4ee61efd567bf196ac575dd86f5fce487fdb53ef06f4f8
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8

FROM ${UV_IMAGE} AS uv

FROM ${AIRFLOW_BASE_IMAGE}

USER airflow
WORKDIR /opt/avanta

# uv: the official image ships 0.13.13 as a package of the airflow user, but the project requires
# 0.13.14 (pyproject: required-version). The build uses the digest-pinned 0.13.14 binary, mounted
# only during the RUN (it does not stay in the image); that step installs, with a verified hash,
# the uv==0.13.14 package of the "airflow" group (the version in the official 3.4.1 constraints),
# so the uv left in the image matches in binary and metadata.

# Dependency layer: changes only when pyproject.toml, uv.lock or the constraints change.
COPY --chown=airflow:0 pyproject.toml uv.lock README.md ./
COPY --chown=airflow:0 infrastructure/airflow/constraints-3.4.1-python3.12.txt ./constraints.txt
RUN --mount=type=cache,target=/tmp/.cache/uv,uid=50000,gid=0 \
    --mount=type=bind,from=uv,source=/uv,target=/opt/uv-build/uv \
    /opt/uv-build/uv export --locked --no-dev --no-emit-project --extra processing --group airflow \
        --format requirements.txt --output-file requirements.txt --quiet \
 && /opt/uv-build/uv pip install --python "$(command -v python)" --require-hashes \
        --requirement requirements.txt --constraint constraints.txt \
 && /opt/uv-build/uv pip check --python "$(command -v python)" \
 && rm requirements.txt

# Platform package layer (changes with the code, does not reinstall dependencies).
COPY --chown=airflow:0 src ./src
RUN --mount=type=cache,target=/tmp/.cache/uv,uid=50000,gid=0 \
    --mount=type=bind,from=uv,source=/uv,target=/opt/uv-build/uv \
    /opt/uv-build/uv pip install --python "$(command -v python)" --no-deps . \
 && rm -rf ./src

# Directory of the auth manager password file (airflow-auth volume).
RUN mkdir -p /opt/airflow/auth && chmod 700 /opt/airflow/auth

COPY --chown=airflow:0 --chmod=755 infrastructure/airflow/init.sh /opt/avanta/airflow-init.sh

WORKDIR /opt/airflow
