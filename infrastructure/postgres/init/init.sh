#!/bin/sh
# Ejecuta init.sql contra el servicio postgres como superusuario.
# Credenciales: PGHOST, PGUSER y PGPASSWORD llegan por entorno (nunca como argumentos).
set -eu

for var in ANALYTICS_DB_NAME ANALYTICS_DB_USER ANALYTICS_DB_PASSWORD SERVING_DB_USER SERVING_DB_PASSWORD \
           CORE_DB_NAME CORE_DB_USER CORE_DB_PASSWORD AIRFLOW_DB_NAME AIRFLOW_DB_USER AIRFLOW_DB_PASSWORD; do
  eval "value=\${$var:-}"
  if [ -z "$value" ]; then
    echo "postgres-init: falta la variable $var" >&2
    exit 1
  fi
done

exec psql --no-psqlrc --dbname postgres --file /init/init.sql
