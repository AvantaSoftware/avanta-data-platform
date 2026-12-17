#!/bin/sh
# =============================================================================================
# Avanta · Inicialización idempotente de MinIO (Data Lake y repositorio central de objetos)
#
# Se ejecuta en cada `docker compose up` desde el servicio minio-init (imagen mc).
# Solo crea lo que falta y sincroniza políticas y cuentas. Nunca borra buckets ni objetos y
# no aplica retenciones destructivas por defecto.
#
# La cuenta root se recibe en MC_HOST_local (variable de entorno, no argumento).
# La imagen mc no incluye grep/sed/jq: las comprobaciones usan `case` de sh.
# =============================================================================================
set -eu

ALIAS=local
POLICY_DIR=/init/policies

log() { echo "minio-init: $*"; }
fail() { echo "minio-init: ERROR: $*" >&2; exit 1; }

[ -n "${MC_HOST_local:-}" ] || fail "falta MC_HOST_local"

bucket_exists() { mc stat --no-color "$ALIAS/$1" >/dev/null 2>&1; }

# ---------------------------------------------------------------------------------------------
# 1. Buckets
#    nombre:versionado:object-lock
#    - versionado: conserva versiones anteriores de originales, publicaciones y evidencias.
#    - object-lock: solo habilita la CAPACIDAD de bloquear objetos (WORM). Sin regla de
#      retención por defecto no bloquea nada; la retención se define cuando el negocio la apruebe.
#      Solo se puede habilitar al crear el bucket, por eso se prepara desde ahora en history y audit.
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
    log "bucket $name ya existe (se conserva)"
  elif [ "$lock" = "on" ]; then
    mc mb --quiet --with-lock "$ALIAS/$name" >/dev/null
    log "bucket $name creado con object lock habilitado (sin retención por defecto)"
  else
    mc mb --quiet "$ALIAS/$name" >/dev/null
    log "bucket $name creado"
  fi

  if [ "$versioning" = "on" ]; then
    mc version enable --quiet "$ALIAS/$name" >/dev/null
  fi

  if [ "$lock" = "on" ]; then
    lockinfo=$(mc retention info --default --json "$ALIAS/$name" 2>&1 || true)
    case "$lockinfo" in
      *'"enabled":"Enabled"'*|*'"enabled": "Enabled"'*) ;;
      *) log "AVISO: $name existía sin object lock; habilitarlo exige recrear el bucket (pendiente de aprobación)";;
    esac
  fi
done

# ---------------------------------------------------------------------------------------------
# 2. Ciclo de vida. Desactivado por defecto (0 días): expirar objetos es destructivo y depende
#    de necesidades del negocio aún no definidas. Si se activa, solo afecta a staging y logs.
# ---------------------------------------------------------------------------------------------
apply_expiry() {
  bucket=$1; days=$2
  [ "${days:-0}" -gt 0 ] 2>/dev/null || { log "ciclo de vida de $bucket: desactivado"; return 0; }
  rules=$(mc ilm rule ls --json "$ALIAS/$bucket" 2>&1 || true)
  case "$rules" in
    *Expiration*) log "ciclo de vida de $bucket: ya existe una regla de expiración (se conserva)";;
    *) mc ilm rule add --quiet --expire-days "$days" "$ALIAS/$bucket" >/dev/null
       log "ciclo de vida de $bucket: expiración a $days días";;
  esac
}
apply_expiry staging "${MINIO_STAGING_EXPIRY_DAYS:-0}"
apply_expiry logs    "${MINIO_LOGS_EXPIRY_DAYS:-0}"

# ---------------------------------------------------------------------------------------------
# 3. Políticas (se crean o se actualizan con el contenido del repositorio)
# ---------------------------------------------------------------------------------------------
for file in "$POLICY_DIR"/*.json; do
  policy=$(basename "$file" .json)
  mc admin policy create "$ALIAS" "$policy" "$file" >/dev/null
  log "política $policy sincronizada"
done

# ---------------------------------------------------------------------------------------------
# 4. Cuentas de servicio: una por consumidor, con una única política.
#    `mc admin user add` crea la cuenta o actualiza su secreto (rotación desde el .env).
# ---------------------------------------------------------------------------------------------
attach_policy() {
  user=$1; policy=$2
  out=$(mc admin policy attach "$ALIAS" "$policy" --user "$user" 2>&1) && return 0
  case "$out" in
    *"already"*|*"Already"*) return 0;;
    *) fail "no se pudo asociar $policy a $user: $out";;
  esac
}

detach_policy() {
  user=$1; policy=$2
  out=$(mc admin policy detach "$ALIAS" "$policy" --user "$user" 2>&1) && {
    log "política heredada $policy retirada de $user"; return 0; }
  return 0   # no estaba asociada
}

ensure_user() {
  label=$1; access=$2; secret=$3; policy=$4
  if [ -z "$access" ] || [ -z "$secret" ]; then
    log "cuenta $label: sin credenciales en el entorno, no se crea"
    return 0
  fi
  mc admin user add "$ALIAS" "$access" "$secret" >/dev/null
  attach_policy "$access" "$policy"
  log "cuenta $label ($access) con política $policy"
}

ensure_user procesamiento "${MINIO_PROCESSING_ACCESS_KEY:-}" "${MINIO_PROCESSING_SECRET_KEY:-}" avanta-processing
ensure_user logs-airflow  "${MINIO_AIRFLOW_LOGS_ACCESS_KEY:-}" "${MINIO_AIRFLOW_LOGS_SECRET_KEY:-}" avanta-airflow-logs
ensure_user log-shipper   "${MINIO_LOG_SHIPPER_ACCESS_KEY:-}" "${MINIO_LOG_SHIPPER_SECRET_KEY:-}" avanta-log-shipper
ensure_user data-serving  "${MINIO_SERVING_ACCESS_KEY:-}" "${MINIO_SERVING_SECRET_KEY:-}" avanta-serving-readonly
# Servicio de IA: solo se crea cuando su equipo solicite acceso (credenciales vacías por defecto).
ensure_user ia            "${MINIO_AI_ACCESS_KEY:-}" "${MINIO_AI_SECRET_KEY:-}" avanta-ai-readonly

# La cuenta de procesamiento de la versión 0.1.0 (avanta-platform) tenía la política amplia
# `avanta-platform`. Si se reutiliza como cuenta de procesamiento, se le retira esa política.
if [ "${MINIO_PROCESSING_ACCESS_KEY:-}" = "avanta-platform" ]; then
  detach_policy avanta-platform avanta-platform
fi

log "inicialización completada"
