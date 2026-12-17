# syntax=docker/dockerfile:1.7
# =============================================================================================
# Avanta · Imagen de Airflow (API server, scheduler, DAG processor y los dos workers Celery)
#
# Base: imagen oficial "slim" de Airflow 3.4.1 (Python 3.12, Debian endurecida, usuario no root
# 50000, dumb-init como PID 1). Se le agregan solo los proveedores necesarios y las dependencias
# de procesamiento, instalados con uv a partir de uv.lock y validados contra el archivo oficial
# de restricciones de Airflow: si el lock se aleja de las restricciones, la construcción falla.
#
# Los dos workers comparten esta imagen y se diferencian por su cola y sus parámetros.
# =============================================================================================
# Referencias fijadas por digest (índice multiplataforma): la etiqueta documenta la versión y el
# digest garantiza que se construye siempre sobre los mismos bytes.
ARG AIRFLOW_BASE_IMAGE=apache/airflow:slim-3.4.1-python3.12@sha256:905da62be50f8121ff4ee61efd567bf196ac575dd86f5fce487fdb53ef06f4f8
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8

FROM ${UV_IMAGE} AS uv

FROM ${AIRFLOW_BASE_IMAGE}

USER airflow
WORKDIR /opt/avanta

# uv: la imagen oficial trae 0.13.13 como paquete del usuario airflow, pero el proyecto exige
# 0.13.14 (pyproject: required-version). La construcción usa el binario 0.13.14 fijado por digest,
# montado solo durante el RUN (no queda en la imagen); ese paso instala, con hash verificado, el
# paquete uv==0.13.14 del grupo "airflow" (la versión de las restricciones oficiales de 3.4.1),
# de modo que el uv que queda en la imagen coincide en binario y metadatos.

# Capa de dependencias: solo cambia cuando cambian pyproject.toml, uv.lock o las restricciones.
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

# Capa del paquete de la plataforma (cambia con el código, no reinstala dependencias).
COPY --chown=airflow:0 src ./src
RUN --mount=type=cache,target=/tmp/.cache/uv,uid=50000,gid=0 \
    --mount=type=bind,from=uv,source=/uv,target=/opt/uv-build/uv \
    /opt/uv-build/uv pip install --python "$(command -v python)" --no-deps . \
 && rm -rf ./src

# Directorio del archivo de contraseñas del gestor de autenticación (volumen airflow-auth).
RUN mkdir -p /opt/airflow/auth && chmod 700 /opt/airflow/auth

COPY --chown=airflow:0 --chmod=755 infrastructure/airflow/init.sh /opt/avanta/airflow-init.sh

WORKDIR /opt/airflow
