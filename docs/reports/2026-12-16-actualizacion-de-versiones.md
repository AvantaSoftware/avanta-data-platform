# Informe — Actualización y estandarización de versiones

**Proyecto:** Avanta Data Platform · **Fase:** cero (entorno local) · **Fecha:** 2026-12-16
**Estado:** completado, salvo la actualización de Docker Desktop (Engine/Compose), que se deja
para el final por decisión del equipo (§9).

Todas las versiones de este informe se obtuvieron de los contenedores en ejecución y de los
entornos Python instalados, no solo de los archivos de configuración.

---

## 1. Versiones anteriores y posteriores

### Cambiadas

| Componente | Antes | Después | Verificado en |
|---|---|---|---|
| Python local | 3.12.15 | **3.12.16** | `.venv` (`uv run python`) |
| uv local | 0.13.1 | **0.13.14** | `uv --version` |
| uv en la imagen de Airflow | 0.13.13 (imagen base) | **0.13.14** | binario y metadatos del paquete en el contenedor |
| uv para construir Data Serving | 0.13.1 | **0.13.14** | etapa `uv` del Dockerfile (no queda en la imagen final) |
| Almacenamiento de objetos | pgsty/minio RELEASE.2026-08-04 | **pgsty/silo RELEASE.2026-12-16T00-00-00Z** | `silo --version` (commit 863e1f307ed2, Go 1.27.5) |
| Cliente de almacenamiento | pgsty/mc RELEASE.2026-12-07 | **pgsty/mc RELEASE.2026-12-16T00-00-00Z** | `mc --version` |
| Fluent Bit | 5.2.1 | **5.2.2** | `fluent-bit --version` |
| Docker Engine | 29.8.2 | 29.8.2 — **pendiente** (§9) | `docker version` |
| Docker Compose | 5.6.0 | 5.6.0 — **pendiente** (§9) | `docker compose version` |

### Mantenidas (comprobadas en ejecución)

| Grupo | Versiones |
|---|---|
| Lenguaje (imágenes) | Python 3.12.16 |
| Orquestación | Airflow 3.4.1 (última estable, publicada el 2026-12-11) · Task SDK 1.4.1 · providers celery 4.0.1, postgres 7.1.2, amazon 9.42.0, standard 1.22.1 · Celery 5.6.3 · Kombu 5.6.2 · amqp 5.4.2 |
| Infraestructura | PostgreSQL 17.12 · RabbitMQ 4.4.2 · Erlang/OTP 29 |
| Librerías | Polars 2.2.0 · SQLAlchemy 2.0.59 · psycopg 3.3.9 · psycopg2-binary 2.9.13 · Alembic 1.20.1 · boto3 1.43.117 · httpx 0.28.1 · Pydantic 2.14.4 · pydantic-settings 2.16.4 · structlog 26.1.0 · FastAPI 0.165.2 · Uvicorn 0.55.0 · pytest 9.2.0 |

`psycopg2-binary` se conserva porque Airflow lo usa para su base de metadatos (conexión
`postgresql+psycopg2`). El código propio de Avanta usa solo psycopg 3.

## 2. Justificación de cada cambio

- **Python 3.12.16:** iguala el entorno local con el de las imágenes. `.python-version` fija el
  parche exacto.
- **uv 0.13.14:**
  - `pyproject.toml` exige `required-version = ">=0.13.14,<0.14"`, de modo que versiones
    anteriores se niegan a operar sobre el proyecto.
  - Las restricciones oficiales de Airflow 3.4.1 fijan precisamente `uv==0.13.14`. La imagen
    base se publicó con 0.13.13, antes de esa actualización.
  - En la imagen de Airflow, uv se instala como paquete del grupo `airflow` con hash verificado,
    para que binario y metadatos coincidan. Así no se sobrescribe a mano el binario de la
    distribución oficial.
  - La construcción usa el binario 0.13.14 fijado por digest, montado solo durante el paso de
    instalación.
- **SILO:** `pgsty/minio` se renombró a `pgsty/silo` el 2026-08-06 y el repositorio antiguo ya no
  recibe versiones (no redirige). 2026-08-04 era la última versión con la marca MinIO.
  Detalle de la decisión en [ADR-0011](../decisions/ADR-0011-migracion-a-pgsty-silo.md).
- **mc 2026-12-16:** es el cliente emparejado con SILO 2026-12-16 en la matriz de componentes
  oficial.
- **Fluent Bit 5.2.2:** versión de parche del mismo menor. La configuración no necesitó cambios.
- **Digests en todas las imágenes:** cada referencia externa en `compose.yaml` y en los
  Dockerfiles lleva `etiqueta@sha256:` (índice multiplataforma). La etiqueta documenta la
  versión; el digest garantiza los mismos bytes en cada construcción. No hay `latest`.
- **`--locked` en lugar de `--frozen` en las construcciones:** la construcción falla si
  `uv.lock` no corresponde a `pyproject.toml`.

## 3. Archivos modificados y creados

| Archivo | Cambio |
|---|---|
| `.python-version` | `3.12` → `3.12.16` |
| `pyproject.toml` | `required-version >=0.13.14,<0.14`; `uv_build >=0.13.14,<0.14`; `uv==0.13.14` en el grupo `airflow`; bloque de restricciones regenerado (185 paquetes) |
| `uv.lock` | Regenerado: 192 paquetes (+`uv`); ninguna otra versión cambió |
| `compose.yaml` | SILO, mc y Fluent Bit nuevos; digests en todas las imágenes; healthcheck nativo `silo healthcheck ready` |
| `infrastructure/docker/airflow.Dockerfile` | Base por digest; uv 0.13.14 de construcción por digest; `--locked` |
| `infrastructure/docker/serving.Dockerfile` | `python:3.12.16-slim-trixie` y uv 0.13.14 por digest; `--locked` |
| `scripts/s3_inventory.py` | **Nuevo.** Inventario de solo lectura (buckets, versionado, lock, cada versión con SHA-256) para comparar antes y después de cambios de almacenamiento |
| `tests/test_repository.py` | **Nuevo.** Secretos, paquetes prohibidos, versiones fijadas, digests y deriva de restricciones |
| `tests/infrastructure/*.py` | **Nuevos.** 7 archivos: almacenamiento, PostgreSQL, RabbitMQ, Airflow/Celery, logs, Data Serving y fixtures |
| `docs/decisions/ADR-0011-migracion-a-pgsty-silo.md` | **Nuevo** |
| `backups/2026-12-16-silo-migration/` | **Nuevo.** Respaldos, inventarios, estados y resultados de Trivy (ignorado por git) |

No se eliminó ningún archivo, volumen, base de datos, bucket ni objeto.

## 4. Digests de las imágenes

| Imagen | Digest (índice) |
|---|---|
| `apache/airflow:slim-3.4.1-python3.12` | `sha256:905da62be50f8121ff4ee61efd567bf196ac575dd86f5fce487fdb53ef06f4f8` |
| `python:3.12.16-slim-trixie` | `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` |
| `ghcr.io/astral-sh/uv:0.13.14` | `sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8` |
| `postgres:17.12-alpine` | `sha256:af0fdbc877fc571fd90e131fc083cd84b6ab35e2123a34192592c016cffb8428` |
| `rabbitmq:4.4.2-management-alpine` | `sha256:edcee80e7b2a6c010fcd8b243e3b70b92fa1f2785abcaac73d54cee3f2028d3b` |
| `pgsty/silo:RELEASE.2026-12-16T00-00-00Z` | `sha256:e4c99e238f95c277084ff4ea3d1767cda5cd53739d1405d86f5bb6cfa5022d8f` |
| `pgsty/mc:RELEASE.2026-12-16T00-00-00Z` | `sha256:6dbd022bd3c11bad8242646240b8fcd28f6facc1121b3616f6d0a49771f05080` |
| `fluent/fluent-bit:5.2.2` | `sha256:eea52a2acac36efb36a1c19b14adce3b739ac2fe75aaa1a2cb6947a314db4caa` |
| `aquasec/trivy:0.77.0` (solo para el análisis) | `sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36` |
| `avanta/airflow:3.4.1-avanta-0.2.0` (construida) | ID `sha256:8c5e600869fffa8b22cb3ffd0e3a166872b12a0a4271bb5e399538d20f479a07` |
| `avanta/data-serving:0.2.0` (construida) | ID `sha256:2ab5a44247d2d738a129bb61acf00d931b4f950757f4dc8488acac5320f61757` |

**Procedencia:**
- Todas las imágenes salen de sus publicadores oficiales en Docker Hub, salvo uv, que sale de
  GHCR (Astral).
- Todas publican atestaciones de construcción, excepto Fluent Bit 5.2.2, que no las publica.
- SILO publica además SBOM SPDX y manifiestos firmados con Sigstore.

## 5. Tamaño de las imágenes

| Imagen | Antes | Después |
|---|---|---|
| avanta/airflow | 1.76 GB | 1.82 GB (base oficial slim: 1.34 GB) |
| avanta/data-serving | 310 MB | 311 MB |
| Almacenamiento (minio → silo) | 216 MB | 245 MB (incluye `mcli` y la consola embebida v2.8.5) |
| mc | 78.3 MB | 78.7 MB |
| fluent-bit | 184 MB | 185 MB |
| postgres / rabbitmq | 439 MB / 292 MB | sin cambio |

Los +60 MB de Airflow vienen de la actualización del paquete uv: el paquete 0.13.13 de la
imagen base queda en una capa inferior. La imagen sigue sin pandas, pyarrow, Dask, Ruff ni
herramientas de compilación.

**Consumo en reposo** (`docker stats`, 10 contenedores con Data Serving): ≈ 2.1 GiB de RAM en
total y < 10 % de CPU. Todos los servicios quedan por debajo de sus límites.

## 6. Vulnerabilidades (Trivy 0.77.0, solo vulnerabilidades, imágenes locales)

| Imagen | Críticas | Altas | Con corrección | Origen de las corregibles |
|---|---|---|---|---|
| rabbitmq 4.4.2 | 0 | 0 | — | — |
| mc 2026-12-16 | 0 | 0 | — | — |
| silo 2026-12-16 | 0 | 1 | 0 | — |
| fluent-bit 5.2.2 | 0 | 7 | 0 | — |
| data-serving | 0 | 60 | 11 | Debian: openssl/libssl3, libc6, libzstd1, passwd |
| postgres 17.12 | 1 | 30 | 31 | Binario `gosu` compilado con Go 1.24.6 |
| airflow | 4 | 133 | 18 | Debian (`linux-libc-dev`, `passwd`) y una copia antigua de `setuptools` 70.3.0 (la activa es 84.2.1) |

**Valoración:**
- **postgres:** las 31 corregibles están en `gosu`, que solo cambia de usuario al arrancar y no
  queda en ejecución. Se resolverá con la próxima reconstrucción oficial.
- **airflow:**
  - La crítica corregible es `linux-libc-dev`, cabeceras de compilación que no se usan en
    ejecución.
  - El resto corregible está en paquetes de gestión de cuentas o en la copia inactiva de
    setuptools.
  - No se modifica la imagen oficial; se espera la siguiente publicación de 3.4.x.
- **data-serving:** es el único caso con correcciones de ejecución ya publicadas (openssl,
  glibc). Opciones:
  - **Recomendada:** fijar el siguiente digest de `python:3.12.16-slim-trixie` cuando las
    incluya. Mantiene la reproducibilidad.
  - Añadir `apt-get upgrade` en la etapa final: corrige ya, pero la construcción deja de ser
    reproducible byte a byte.
- **Ningún servicio está expuesto fuera de 127.0.0.1.**

**Dependencias Python:**
- `uv pip check` en local, en la imagen de Airflow y en la construcción de Data Serving:
  compatibles.
- La imagen de Airflow contiene exactamente las versiones de `uv.lock`. Solo faltan `colorama`
  (solo Windows) y `httpx2-jsfetch` (solo Emscripten).
- La librería cliente `redis` 6.4.0 llega transitivamente: `apache-airflow-providers-celery`
  declara `celery[redis]`. No hay servidor Redis ni se usa.
- Los resultados JSON completos están en `backups/2026-12-16-silo-migration/trivy/` (solo en
  local).

## 7. Pruebas — resultados reales

Suite: `uv run --locked --all-extras pytest`. **63 pruebas superadas, 0 fallidas, 0 omitidas**
contra el stack ya migrado a SILO.

| Validación solicitada | Resultado | Cómo se comprobó |
|---|---|---|
| Arranque de todos los contenedores | ✅ | `docker compose up -d --wait`; los 4 init terminan con 0; 0 reinicios |
| Healthchecks | ✅ | Todos `healthy`. Fluent Bit no tiene healthcheck de contenedor (riesgo §11) |
| Conectividad entre servicios | ✅ | Run extremo a extremo: API → scheduler → RabbitMQ → workers → PostgreSQL → SILO |
| Persistencia de PostgreSQL | ✅ | Contenedor recreado: OIDs de las 5 bases, `dag_run` y revisión Alembic idénticos |
| Buckets: existencia e integridad | ✅ | 10 buckets con versionado/lock esperados; 78/78 objetos previos con el mismo version_id, tamaño y SHA-256 |
| Lectura y escritura S3 | ✅ | Por cuenta de servicio, con casos permitidos y denegados |
| Lectura y escritura Parquet | ✅ | Polars `write_parquet`, `read_parquet` y `scan_parquet` con filtro, directo sobre `s3://silver` |
| CeleryExecutor | ✅ | DAG `infra_smoke_celery_queues` en estado `success` |
| Distribución por RabbitMQ | ✅ | Colas `etl` y `documents` con consumidores; cada tarea en su cola |
| Pruebas en ambos workers | ✅ | `hostname` de la tarea: `worker-etl…` y `worker-documents…` |
| Logs remotos de Airflow | ✅ | Un archivo por tarea en `logs/airflow/dag_id=…/run_id=…/` |
| Transferencia por Fluent Bit | ✅ | Lotes `.jsonl.gz` recientes de los 6 servicios núcleo |
| Recuperación tras interrupciones | ✅ | Dos cortes reales de MinIO/SILO (12 s, y el de la migración): los registros producidos durante el corte se entregaron después |
| Solo lectura de Data Serving | ✅ | PostgreSQL rechaza CREATE e INSERT incluso con `SET default_transaction_read_only = off`; sin acceso a otras bases; S3 limitado a gold y `documents/redactados`; `/health/ready` 200 |
| `uv pip check` | ✅ | Local (46 paquetes) y en la imagen de Airflow (188) |
| `uv sync --locked` | ✅ | `.venv` recreado desde cero con Python 3.12.16 |
| Sin conflictos de dependencias | ✅ | 185 paquetes compartidos con las restricciones de Airflow, 0 diferencias |
| Polars × Celery | ✅ | Por worker: concurrencia 2 × 1 hilo de Polars = 2 hilos = límite de 2.0 CPU. El contenedor ve 6 CPU: sin `POLARS_MAX_THREADS` habría 12 hilos sobre 2 CPU |

**Compatibilidad de SILO** (punto 10 de la solicitud), comprobada antes en un volumen clonado y
aislado y repetida después sobre los datos reales:
- boto3 con SigV4: ✅
- Checksums SHA-256 (se rechaza un checksum incorrecto): ✅
- URLs prefirmadas (una firma alterada da 403): ✅
- Object Lock en modo GOVERNANCE (bloquea el borrado salvo bypass explícito): ✅
- Políticas IAM con decodificación JSON estricta: `minio-init` ejecutado dos veces, idempotente: ✅
- Polars con Parquet: ✅
- Logs remotos de Airflow: ✅
- Fluent Bit: ✅

## 8. Problemas de compatibilidad encontrados

| Problema | Resolución |
|---|---|
| SILO responde `InvalidRequest` ("WORM protected") en lugar del `AccessDenied` de AWS al borrar una versión bloqueada | Comportamiento correcto. La prueba acepta ambos códigos |
| SILO añade la política integrada `consolereadonly` | Informativo; no afecta a las cuentas |
| Un cliente boto3 sin `signature_version` generó URLs prefirmadas SigV2 | El cliente de la plataforma ya fuerza `s3v4`. Las pruebas usan ahora la misma fábrica de clientes |
| `.env` con comentarios al final de la línea: `docker run --env-file` los incluye en el valor | Usar siempre `docker compose`. Los scripts propios aplican la misma regla que Compose |
| La imagen `mc` no incluye `awk` ni `sed` | El inventario se hace en Python con boto3 |
| Docker Scout exige iniciar sesión en Docker Hub | Se usó Trivy, sin credenciales |

## 9. Pendiente: Docker Engine 29.10.2 y Compose 5.8.1

- El equipo tiene **Docker Desktop 4.95.0** (Engine 29.8.2, Compose 5.6.0).
- Engine 29.10.2 llega con **Docker Desktop 4.103.0**, que también trae una versión de Compose
  ≥ 5.8.1. Verificar el número exacto tras instalar.
- El procedimiento oficial en Windows es actualizar Docker Desktop:
  - desde la interfaz: *Settings → Software updates*;
  - o, en una terminal de administrador: `winget upgrade Docker.DockerDesktop`.
- La actualización requiere permisos de administrador y reinicia el motor de Docker. No toca los
  volúmenes.

**Después de actualizar:**
```bash
docker version --format '{{.Server.Version}}'   # esperado 29.10.2
docker compose version --short                  # esperado ≥ 5.8.1
docker compose up -d --wait
uv run --locked --all-extras pytest
```

## 10. Configuraciones preservadas

- **Volúmenes:** `postgres-data`, `minio-data`, `rabbitmq-data`, `airflow-logs`,
  `airflow-auth` y `fluent-bit-buffer`, sin recrear.
- **Servicio de almacenamiento:** conserva el nombre `minio`, el puerto 9000, las variables
  `MINIO_*`, las cuentas, las políticas y los buckets, incluidos los heredados `artifacts` y
  `avanta_product`, pendientes de decisión.
- **Sin cambios:** la configuración de Airflow, Celery, RabbitMQ, Fluent Bit y PostgreSQL, los
  límites de recursos y el enlace exclusivo a 127.0.0.1.

## 11. Riesgos pendientes

1. **Rollback de SILO a MinIO 2026-08-04:**
   - SILO puede actualizar metadatos en `.minio.sys`, que una versión anterior podría no
     aceptar.
   - Por eso el rollback seguro es **restaurar el volumen** desde el respaldo en frío, no solo
     cambiar la imagen (§12).
2. **Fluent Bit sin healthcheck de contenedor:** la imagen es distroless y no incluye curl. Su
   estado se vigila por la llegada de lotes recientes (prueba
   `test_logs_are_recent_and_structured`).
3. **Vulnerabilidades corregibles en Debian (data-serving):** pendientes del siguiente digest de
   la imagen base (§6).
4. **Credenciales heredadas sin rotar:** las contraseñas del superusuario de PostgreSQL y del
   administrador de RabbitMQ siguen siendo las del entorno anterior.
5. **Fluent Bit 5.2.2 no publica atestaciones de procedencia;** su verificación se apoya solo
   en el digest.

## 12. Procedimiento de rollback

Los respaldos están en `backups/2026-12-16-silo-migration/` (solo en el equipo local, nunca en
el repositorio); verifique primero con `sha256sum -c SHA256SUMS`:

| Archivo | Contenido |
|---|---|
| `minio-data-precutover.tar.gz` | Respaldo en frío inmediatamente antes de la migración |
| `minio-data.tar.gz` | Respaldo en frío anterior |
| `postgres-dumpall.sql.gz` | Volcado lógico de PostgreSQL (contiene hashes de contraseñas) |
| `rabbitmq-definitions.json.gz` | Definiciones de RabbitMQ |
| `rollback-images.txt` | Digests de las imágenes anteriores |
| `inventory-before.txt` / `inventory-after.txt` / `iam-before.txt` | Inventarios para comparar |

**Almacenamiento (SILO → MinIO 2026-08-04):**
1. Copiar fuera los logs escritos después de la migración, si se quieren conservar (por
   ejemplo con `mc mirror local/logs`).
2. `docker compose stop` (sin `-v`).
3. En `compose.yaml`, restaurar las imágenes anteriores:
   - `pgsty/minio:RELEASE.2026-08-04T00-00-00Z@sha256:b6bfe7239bfc83fb90d31612d9704d86039dd714f7904b3f1ad68f211e602372`
   - `pgsty/mc:RELEASE.2026-12-07T07-00-00Z@sha256:a06865b0188e26e91e710f38ade6025c71de209a90035607822f1518f949e6b9`
   - `fluent/fluent-bit:5.2.1@sha256:8db4e4fc1009fd6dabac7e6a3366ad006ca0c3a140ea938db79044d52964943d`

   Y el healthcheck anterior:
   `["CMD", "curl", "--fail", "--silent", "--max-time", "4", "http://localhost:9000/minio/health/live"]`.
4. Restaurar el volumen desde `minio-data-precutover.tar.gz`: vaciar `avanta_minio-data` y
   extraer el tar con un contenedor `alpine`, igual que se creó el respaldo. **No ejecutar
   nunca dos servidores sobre el mismo volumen.**
5. `docker compose up -d --wait`.
6. Comprobar con `uv run python scripts/s3_inventory.py`, comparando contra
   `inventory-before.txt`, y con `uv run --locked --all-extras pytest`.

**Python y uv:**
1. Restaurar `.python-version` (3.12.15).
2. En `pyproject.toml`: `required-version`, `uv_build` y quitar `uv==0.13.14` del grupo
   `airflow`.
3. `python scripts/sync_airflow_constraints.py && uv lock && uv sync --locked --all-extras`.

**Imágenes:**
1. Revertir los Dockerfiles.
2. `docker compose build`.
3. `docker compose up -d --wait`.

PostgreSQL y RabbitMQ no cambiaron de versión: no necesitan rollback de datos. Si hiciera
falta, están disponibles el volcado y las definiciones.
