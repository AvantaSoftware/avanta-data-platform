#!/bin/sh
# Runs init.sql against the postgres service as superuser.
# Credentials: PGHOST, PGUSER and PGPASSWORD arrive through the environment (never as arguments).
set -eu

for var in ANALYTICS_DB_NAME ANALYTICS_DB_USER ANALYTICS_DB_PASSWORD SERVING_DB_USER SERVING_DB_PASSWORD \
           CORE_DB_NAME CORE_DB_USER CORE_DB_PASSWORD AIRFLOW_DB_NAME AIRFLOW_DB_USER AIRFLOW_DB_PASSWORD; do
  eval "value=\${$var:-}"
  if [ -z "$value" ]; then
    echo "postgres-init: missing variable $var" >&2
    exit 1
  fi
done

exec psql --no-psqlrc --dbname postgres --file /init/init.sql
