#!/bin/sh
# =============================================================================================
# Avanta · Inicialización idempotente de RabbitMQ (servicio rabbitmq-init)
#
# Usa la API de gestión mediante rabbitmqadmin v2. La cuenta administradora llega por las
# variables RABBITMQADMIN_USERNAME / RABBITMQADMIN_PASSWORD (no como argumentos).
#
# Prepara: vhost aislado, usuario dedicado de Airflow sin etiquetas de gestión, permisos solo en
# ese vhost, límites del vhost y tiempo máximo de confirmación para tareas largas.
# No declara colas: CeleryExecutor declara `etl` y `documents` con los argumentos que espera
# (pre-declararlas con otros argumentos provocaría PRECONDITION_FAILED). No crea productores,
# consumidores ni mensajes de negocio.
# =============================================================================================
set -eu

log() { echo "rabbitmq-init: $*"; }
fail() { echo "rabbitmq-init: ERROR: $*" >&2; exit 1; }

for var in RABBITMQADMIN_USERNAME RABBITMQADMIN_PASSWORD RABBITMQ_VHOST RABBITMQ_AIRFLOW_USER RABBITMQ_AIRFLOW_PASSWORD; do
  eval "value=\${$var:-}"
  [ -n "$value" ] || fail "falta la variable $var"
done

admin() { rabbitmqadmin --non-interactive --quiet "$@"; }

# 1. Virtual host aislado (declarar uno existente no lo modifica).
admin declare vhost --name "$RABBITMQ_VHOST" >/dev/null
log "vhost $RABBITMQ_VHOST listo"

# 2. Usuario dedicado sin etiquetas: puede usar AMQP pero no la consola de gestión.
#    Declararlo de nuevo sincroniza la contraseña con el .env (rotación).
admin declare user --name "$RABBITMQ_AIRFLOW_USER" --password "$RABBITMQ_AIRFLOW_PASSWORD" --tags "" >/dev/null
admin declare permissions --vhost "$RABBITMQ_VHOST" --username "$RABBITMQ_AIRFLOW_USER" \
  --configure ".*" --write ".*" --read ".*" >/dev/null
log "usuario $RABBITMQ_AIRFLOW_USER con permisos solo en $RABBITMQ_VHOST"

# 3. Límites del vhost (protección contra saturación).
admin vhost_limits declare --vhost "$RABBITMQ_VHOST" --name max-connections --value "${RABBITMQ_VHOST_MAX_CONNECTIONS:-200}" >/dev/null
admin vhost_limits declare --vhost "$RABBITMQ_VHOST" --name max-queues --value "${RABBITMQ_VHOST_MAX_QUEUES:-200}" >/dev/null
log "límites del vhost: conexiones=${RABBITMQ_VHOST_MAX_CONNECTIONS:-200} colas=${RABBITMQ_VHOST_MAX_QUEUES:-200}"

# 4. Tiempo máximo que un consumidor puede retener un mensaje sin confirmarlo. Celery confirma
#    al terminar la tarea (acks_late), así que debe superar la tarea batch más larga.
admin policies declare --vhost "$RABBITMQ_VHOST" --name avanta-consumer-timeout --pattern ".*" \
  --apply-to queues --priority 0 \
  --definition "{\"consumer-timeout\": ${RABBITMQ_CONSUMER_TIMEOUT_MS:-36000000}}" >/dev/null
log "consumer-timeout=${RABBITMQ_CONSUMER_TIMEOUT_MS:-36000000} ms en $RABBITMQ_VHOST"

# 5. Aviso si existe el usuario guest (no se borra automáticamente).
users=$(admin users list 2>/dev/null || true)
case "$users" in
  *" guest "*) log "AVISO: existe el usuario guest; solo acepta conexiones locales (loopback_users)";;
esac

log "inicialización completada"
