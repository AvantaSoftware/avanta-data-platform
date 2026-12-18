#!/bin/sh
# =============================================================================================
# Avanta · Idempotent MinIO initialisation (Data Lake and central object repository)
#
# Runs on every `docker compose up` from the minio-init service (mc image).
# It only creates what is missing and synchronises policies and accounts. It never deletes
# buckets or objects and applies no destructive retention by default.
#
# The root account arrives in MC_HOST_local (environment variable, not an argument).
# The mc image has no grep/sed/jq: checks use sh `case`.
# =============================================================================================
set -eu

ALIAS=local
POLICY_DIR=/init/policies

log() { echo "minio-init: $*"; }
fail() { echo "minio-init: ERROR: $*" >&2; exit 1; }

[ -n "${MC_HOST_local:-}" ] || fail "MC_HOST_local is missing"

bucket_exists() { mc stat --no-color "$ALIAS/$1" >/dev/null 2>&1; }

# ---------------------------------------------------------------------------------------------
# 1. Buckets
#    name:versioning:object-lock
#    - versioning: keeps previous versions of originals, publications and evidence.
#    - object-lock: only enables the ABILITY to lock objects (WORM). Without a default retention
#      rule it locks nothing; retention is defined once the business approves it.
#      It can only be enabled when the bucket is created, so history and audit get it now.
# ---------------------------------------------------------------------------------------------
BUCKETS="
bronze:on:off
staging:off:off
silver:off:off
gold:on:off
documents:on:off
history:on:on
logs:off:off
audit:on:on
manifests:on:off
quarantine:off:off
"

for spec in $BUCKETS; do
  name=${spec%%:*}; rest=${spec#*:}; versioning=${rest%%:*}; lock=${rest#*:}

  if bucket_exists "$name"; then
    log "bucket $name already exists (kept)"
  elif [ "$lock" = "on" ]; then
    mc mb --quiet --with-lock "$ALIAS/$name" >/dev/null
    log "bucket $name created with object lock enabled (no default retention)"
  else
    mc mb --quiet "$ALIAS/$name" >/dev/null
    log "bucket $name created"
  fi

  if [ "$versioning" = "on" ]; then
    mc version enable --quiet "$ALIAS/$name" >/dev/null
  fi

  if [ "$lock" = "on" ]; then
    lockinfo=$(mc retention info --default --json "$ALIAS/$name" 2>&1 || true)
    case "$lockinfo" in
      *'"enabled":"Enabled"'*|*'"enabled": "Enabled"'*) ;;
      *) log "WARNING: $name existed without object lock; enabling it requires recreating the bucket (pending approval)";;
    esac
  fi
done

# ---------------------------------------------------------------------------------------------
# 2. Lifecycle. Disabled by default (0 days): expiring objects is destructive and depends on
#    business needs not yet defined. When enabled, it only affects staging and logs.
# ---------------------------------------------------------------------------------------------
apply_expiry() {
  bucket=$1; days=$2
  [ "${days:-0}" -gt 0 ] 2>/dev/null || { log "lifecycle of $bucket: disabled"; return 0; }
  rules=$(mc ilm rule ls --json "$ALIAS/$bucket" 2>&1 || true)
  case "$rules" in
    *Expiration*) log "lifecycle of $bucket: an expiration rule already exists (kept)";;
    *) mc ilm rule add --quiet --expire-days "$days" "$ALIAS/$bucket" >/dev/null
       log "lifecycle of $bucket: expiration after $days days";;
  esac
}
apply_expiry staging "${MINIO_STAGING_EXPIRY_DAYS:-0}"
apply_expiry logs    "${MINIO_LOGS_EXPIRY_DAYS:-0}"

# ---------------------------------------------------------------------------------------------
# 3. Policies (created or updated with the repository content)
# ---------------------------------------------------------------------------------------------
for file in "$POLICY_DIR"/*.json; do
  policy=$(basename "$file" .json)
  mc admin policy create "$ALIAS" "$policy" "$file" >/dev/null
  log "policy $policy synchronised"
done

# ---------------------------------------------------------------------------------------------
# 4. Service accounts: one per consumer, with a single policy.
#    `mc admin user add` creates the account or updates its secret (rotation from the .env).
# ---------------------------------------------------------------------------------------------
attach_policy() {
  user=$1; policy=$2
  out=$(mc admin policy attach "$ALIAS" "$policy" --user "$user" 2>&1) && return 0
  case "$out" in
    *"already"*|*"Already"*) return 0;;
    *) fail "could not attach $policy to $user: $out";;
  esac
}

detach_policy() {
  user=$1; policy=$2
  out=$(mc admin policy detach "$ALIAS" "$policy" --user "$user" 2>&1) && {
    log "legacy policy $policy detached from $user"; return 0; }
  return 0   # it was not attached
}

ensure_user() {
  label=$1; access=$2; secret=$3; policy=$4
  if [ -z "$access" ] || [ -z "$secret" ]; then
    log "account $label: no credentials in the environment, not created"
    return 0
  fi
  mc admin user add "$ALIAS" "$access" "$secret" >/dev/null
  attach_policy "$access" "$policy"
  log "account $label ($access) with policy $policy"
}

ensure_user processing    "${MINIO_PROCESSING_ACCESS_KEY:-}" "${MINIO_PROCESSING_SECRET_KEY:-}" avanta-processing
ensure_user logs-airflow  "${MINIO_AIRFLOW_LOGS_ACCESS_KEY:-}" "${MINIO_AIRFLOW_LOGS_SECRET_KEY:-}" avanta-airflow-logs
ensure_user log-shipper   "${MINIO_LOG_SHIPPER_ACCESS_KEY:-}" "${MINIO_LOG_SHIPPER_SECRET_KEY:-}" avanta-log-shipper
ensure_user data-serving  "${MINIO_SERVING_ACCESS_KEY:-}" "${MINIO_SERVING_SECRET_KEY:-}" avanta-serving-readonly
# AI service: created only when its team requests access (empty credentials by default).
ensure_user ai            "${MINIO_AI_ACCESS_KEY:-}" "${MINIO_AI_SECRET_KEY:-}" avanta-ai-readonly

# The version 0.1.0 processing account (avanta-platform) had the broad `avanta-platform`
# policy. If it is reused as the processing account, that policy is detached.
if [ "${MINIO_PROCESSING_ACCESS_KEY:-}" = "avanta-platform" ]; then
  detach_policy avanta-platform avanta-platform
fi

log "initialisation completed"
