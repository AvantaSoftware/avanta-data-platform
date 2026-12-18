#!/bin/sh
# =============================================================================================
# Avanta · Idempotent RabbitMQ initialisation (rabbitmq-init service)
#
# Uses the management API through rabbitmqadmin v2. The admin account arrives through the
# RABBITMQADMIN_USERNAME / RABBITMQADMIN_PASSWORD variables (not as arguments).
#
# Prepares: an isolated vhost, a dedicated Airflow user without management tags, permissions on
# that vhost only, vhost limits and the maximum acknowledgement time for long tasks.
# It declares no queues: the CeleryExecutor declares `etl` and `documents` with the arguments it
# expects (pre-declaring them with other arguments would cause PRECONDITION_FAILED). It creates no
# business producers, consumers or messages.
# =============================================================================================
set -eu

log() { echo "rabbitmq-init: $*"; }
fail() { echo "rabbitmq-init: ERROR: $*" >&2; exit 1; }

for var in RABBITMQADMIN_USERNAME RABBITMQADMIN_PASSWORD RABBITMQ_VHOST RABBITMQ_AIRFLOW_USER RABBITMQ_AIRFLOW_PASSWORD; do
  eval "value=\${$var:-}"
  [ -n "$value" ] || fail "missing variable $var"
done

admin() { rabbitmqadmin --non-interactive --quiet "$@"; }

# 1. Isolated virtual host (declaring an existing one does not modify it).
admin declare vhost --name "$RABBITMQ_VHOST" >/dev/null
log "vhost $RABBITMQ_VHOST ready"

# 2. Dedicated user without tags: it can use AMQP but not the management console.
#    Declaring it again synchronises the password with the .env (rotation).
admin declare user --name "$RABBITMQ_AIRFLOW_USER" --password "$RABBITMQ_AIRFLOW_PASSWORD" --tags "" >/dev/null
admin declare permissions --vhost "$RABBITMQ_VHOST" --username "$RABBITMQ_AIRFLOW_USER" \
  --configure ".*" --write ".*" --read ".*" >/dev/null
log "user $RABBITMQ_AIRFLOW_USER with permissions on $RABBITMQ_VHOST only"

# 3. Vhost limits (protection against overload).
admin vhost_limits declare --vhost "$RABBITMQ_VHOST" --name max-connections --value "${RABBITMQ_VHOST_MAX_CONNECTIONS:-200}" >/dev/null
admin vhost_limits declare --vhost "$RABBITMQ_VHOST" --name max-queues --value "${RABBITMQ_VHOST_MAX_QUEUES:-200}" >/dev/null
log "vhost limits: connections=${RABBITMQ_VHOST_MAX_CONNECTIONS:-200} queues=${RABBITMQ_VHOST_MAX_QUEUES:-200}"

# 4. Maximum time a consumer can hold a message without acknowledging it. Celery acknowledges
#    when the task finishes (acks_late), so it must exceed the longest batch task.
admin policies declare --vhost "$RABBITMQ_VHOST" --name avanta-consumer-timeout --pattern ".*" \
  --apply-to queues --priority 0 \
  --definition "{\"consumer-timeout\": ${RABBITMQ_CONSUMER_TIMEOUT_MS:-36000000}}" >/dev/null
log "consumer-timeout=${RABBITMQ_CONSUMER_TIMEOUT_MS:-36000000} ms on $RABBITMQ_VHOST"

# 5. Warning if the guest user exists (it is not deleted automatically).
users=$(admin users list 2>/dev/null || true)
case "$users" in
  *" guest "*) log "WARNING: the guest user exists; it only accepts local connections (loopback_users)";;
esac

log "initialisation completed"
