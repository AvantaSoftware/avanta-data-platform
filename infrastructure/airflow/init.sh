#!/usr/bin/env bash
# =============================================================================================
# Avanta · Inicialización de Airflow (servicio airflow-init)
#
# 1. Aplica únicamente las migraciones oficiales de Airflow sobre airflow_metadata.
# 2. Escribe el archivo de contraseñas del gestor de autenticación (SimpleAuthManager) a partir
#    de AIRFLOW_ADMIN_PASSWORD, con permisos 600, en un volumen compartido con el API server.
# 3. Verifica la configuración efectiva (ejecutor, broker, result backend, logs remotos).
# Idempotente: `airflow db migrate` no hace nada si el esquema ya está al día.
# =============================================================================================
set -euo pipefail

log() { echo "airflow-init: $*"; }

: "${AIRFLOW_ADMIN_USER:?falta AIRFLOW_ADMIN_USER}"
: "${AIRFLOW_ADMIN_PASSWORD:?falta AIRFLOW_ADMIN_PASSWORD}"
: "${AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE:?falta la ruta del archivo de contraseñas}"

log "migrando airflow_metadata (solo migraciones oficiales de Airflow)"
airflow db migrate

passwords_file="$AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE"
umask 077
python - "$passwords_file" <<'PY'
import json, os, sys
path = sys.argv[1]
tmp = f"{path}.tmp"
with open(tmp, "w", encoding="utf-8") as fh:
    json.dump({os.environ["AIRFLOW_ADMIN_USER"]: os.environ["AIRFLOW_ADMIN_PASSWORD"]}, fh)
os.replace(tmp, path)
PY
log "credenciales del usuario ${AIRFLOW_ADMIN_USER} sincronizadas"

for key in "core executor" "celery result_backend" "operators default_queue" "logging remote_logging" "logging remote_base_log_folder" "core default_timezone"; do
  # shellcheck disable=SC2086
  value=$(airflow config get-value $key)
  case "$key" in
    "celery result_backend") value="${value%%://*}://***";;   # no imprimir credenciales
  esac
  log "config [$key] = $value"
done

log "inicialización completada"
