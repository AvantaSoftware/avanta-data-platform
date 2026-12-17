# ADR-0011 — Migrar el almacenamiento de objetos de pgsty/minio a PGSTY SILO

- **Estado:** aceptada e implementada (2026-12-16)
- **Sustituye en parte a:** ADR-0006 (elección del fork comunitario de MinIO)

## Contexto

La plataforma usaba `pgsty/minio:RELEASE.2026-08-04T00-00-00Z`. El 2026-08-06 el proyecto se
renombró a **PGSTY SILO** (`pgsty/silo`). El repositorio `pgsty/minio` ya no recibe versiones y
no redirige al nuevo, así que seguir en él implicaba quedarse sin correcciones de seguridad.

## Verificación previa

| Aspecto | Hallazgo |
|---|---|
| Licencia | AGPL-3.0-or-later, igual que MinIO. Sin CLA; el proyecto se compromete a no cambiarla. Uso interno sin modificaciones: sin obligaciones nuevas |
| Mantenimiento | Versiones cada 1–2 meses (como máximo cada trimestre), avisos públicos por cada corrección de seguridad, SBOM SPDX y manifiestos firmados con Sigstore |
| Compatibilidad S3 | Se mantienen la API S3, SigV4, el formato `.minio.sys`, las variables `MINIO_*`, las rutas `/minio/*` y los ARN `arn:minio:*` |
| Cambios relevantes | Decodificación JSON estricta de políticas; borrar una versión exige `s3:DeleteObjectVersion`; cliente `mcli` (con alias `mc`); healthcheck nativo `silo healthcheck ready` |
| Formato del volumen | `xl-single`, que se monta en el sitio según la guía oficial |

## Decisión

- Usar `pgsty/silo:RELEASE.2026-12-16T00-00-00Z` y `pgsty/mc:RELEASE.2026-12-16T00-00-00Z`,
  fijados por digest.
- Mantener el nombre del servicio (`minio`), el volumen, el puerto y las credenciales, para no
  tocar a los demás servicios.

## Procedimiento seguido

1. Inventario base: buckets, versionado, lock, IAM y SHA-256 de cada versión de objeto.
2. Respaldo en frío del volumen.
3. Ensayo sobre una copia del volumen en un proyecto Compose aislado:
   - inventario idéntico;
   - `minio-init` ejecutado dos veces;
   - 20 pruebas de almacenamiento superadas.
4. Respaldo en frío inmediatamente antes de la migración; parada; cambio de imagen; arranque.
5. Verificación: 78/78 objetos idénticos y 63/63 pruebas de la plataforma superadas.

## Consecuencias

- Correcciones de seguridad continuas para el almacenamiento.
- El rollback a una versión anterior exige restaurar el volumen desde el respaldo: SILO puede
  actualizar metadatos que versiones antiguas no aceptan.
- La compatibilidad con MinIO original es de "mejor esfuerzo": cada actualización de SILO debe
  tratarse como migración (leer las notas de versión, ensayar y respaldar).
