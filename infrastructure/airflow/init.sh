#!/usr/bin/env bash
# =============================================================================================
# Avanta · Airflow initialisation (airflow-init service)
#
# 1. Applies only the official Airflow migrations to airflow_metadata.
# 2. Writes the auth manager (SimpleAuthManager) password file from AIRFLOW_ADMIN_PASSWORD, with
#    600 permissions, on a volume shared with the API server.
# 3. Checks the effective configuration (executor, broker, result backend, remote logs).
# Idempotent: `airflow db migrate` does nothing if the schema is already up to date.
# =============================================================================================
set -euo pipefail

log() { echo "airflow-init: $*"; }

: "${AIRFLOW_ADMIN_USER:?AIRFLOW_ADMIN_USER is missing}"
: "${AIRFLOW_ADMIN_PASSWORD:?AIRFLOW_ADMIN_PASSWORD is missing}"
: "${AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE:?the password file path is missing}"

log "migrating airflow_metadata (official Airflow migrations only)"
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
log "credentials of user ${AIRFLOW_ADMIN_USER} synchronised"

for key in "core executor" "celery result_backend" "operators default_queue" "logging remote_logging" "logging remote_base_log_folder" "core default_timezone"; do
  # shellcheck disable=SC2086
  value=$(airflow config get-value $key)
  case "$key" in
    "celery result_backend") value="${value%%://*}://***";;   # never print credentials
  esac
  log "config [$key] = $value"
done

log "initialisation completed"
