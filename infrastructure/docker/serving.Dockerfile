# syntax=docker/dockerfile:1.7
# =============================================================================================
# Avanta · Imagen de la Data Serving API (FastAPI), independiente de Airflow.
#
# Multi-stage: el builder resuelve el entorno con uv desde uv.lock; la imagen final solo copia el
# entorno virtual (sin uv, sin cachés, sin herramientas de compilación) y corre sin root.
# =============================================================================================
# Referencias fijadas por digest (índice multiplataforma).
ARG PYTHON_IMAGE=python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8

FROM ${UV_IMAGE} AS uv

FROM ${PYTHON_IMAGE} AS builder
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /build

# Dependencias primero (capa reutilizable mientras no cambie el lock).
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-dev --no-install-project --extra serving

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --extra serving

FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10001 avanta \
 && useradd --system --uid 10001 --gid avanta --no-create-home --shell /usr/sbin/nologin avanta
COPY --from=builder /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
USER avanta
EXPOSE 8000
STOPSIGNAL SIGTERM
ENTRYPOINT ["python", "-m", "avanta_data.serving"]
