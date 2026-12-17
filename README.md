# Avanta Data Engineering Platform

Base local de la plataforma de datos de Avanta (fase cero): infraestructura, configuración y
pruebas. Todavía **no** contiene lógica de negocio, DAGs productivos, pipelines ETL, endpoints de
negocio ni inteligencia artificial.

## Componentes

| Servicio | Tecnología | Función |
|---|---|---|
| `postgres` | PostgreSQL 17.12 | Bases `avanta_analytics` (esquemas `business`, `metadata`, `pipeline`), `avanta_core` (vacía) y `airflow_metadata` |
| `minio` | PGSTY SILO 2026-12-16 (S3) | Buckets `bronze`, `staging`, `silver`, `gold`, `documents`, `history`, `logs`, `audit`, `manifests`, `quarantine` |
| `rabbitmq` | RabbitMQ 4.4.2 | Broker de Celery (vhost `avanta`) |
| `airflow-*` | Airflow 3.4.1 + CeleryExecutor | API server, scheduler, DAG processor y dos workers: colas `etl` y `documents` |
| `fluent-bit` | Fluent Bit 5.2.2 | Envía los logs de los contenedores a `logs/services/` |
| `data-serving` | FastAPI (perfil `serving`) | API de lectura; por ahora solo `/health` y `/health/ready` |

Python 3.12.16 · uv 0.13.14 · Polars 2.2.0 · SQLAlchemy 2.0 (Core) · psycopg 3. Todas las imágenes
están fijadas por digest. Versiones y decisiones detalladas en
[`docs/reports/2026-12-16-actualizacion-de-versiones.md`](docs/reports/2026-12-16-actualizacion-de-versiones.md).

Todos los puertos se publican solo en `127.0.0.1`.

## Requisitos

- Docker Desktop con Docker Compose v2 (asignar al menos 6 CPU y 7 GB de RAM a la VM de Docker).
- [uv](https://docs.astral.sh/uv/) ≥ 0.13.14, < 0.14. uv instala Python 3.12.16 automáticamente.

## Puesta en marcha

```bash
# 1. Generar .env con secretos aleatorios a partir de .env.example (no sobrescribe uno existente)
python scripts/init_env.py

# 2. Construir y levantar la plataforma (los inicializadores son idempotentes)
docker compose up -d --build --wait

# 3. (Opcional) Data Serving
docker compose --profile serving up -d --wait data-serving
```

Accesos locales (puertos por defecto, configurables en `.env`):

- Airflow: http://127.0.0.1:8088 (usuario `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD`).
- Consola de SILO: http://127.0.0.1:9001.
- Gestión de RabbitMQ: http://127.0.0.1:15672.

## Operación

```bash
docker compose ps                      # estado y healthchecks
docker compose logs -f <servicio>      # logs de un servicio
docker compose stop                    # detener sin borrar nada
docker compose down                    # eliminar contenedores; los volúmenes se conservan
```

> **Nunca** use `docker compose down -v` sin un respaldo: borra los volúmenes con los datos.

## Entorno de desarrollo y pruebas

```bash
uv sync --locked --all-extras                    # entorno local reproducible desde uv.lock
uv run --locked --all-extras pytest              # todas las pruebas (requiere el stack levantado)
uv run --locked pytest tests/test_repository.py  # solo comprobaciones estáticas, sin Docker
```

Las pruebas de `tests/infrastructure/` se ejecutan contra el stack real: aislamiento de bases,
Data Serving de solo lectura, permisos S3 por cuenta, URLs prefirmadas, Object Lock, Parquet con
Polars, CeleryExecutor por cola, logs remotos y transferencia de logs.

Las dependencias de Airflow siguen las restricciones oficiales de Airflow 3.4.1. Después de
cambiar dependencias:

```bash
python scripts/sync_airflow_constraints.py --check   # detecta desviaciones respecto a Airflow
uv lock
```

## Estructura

```
compose.yaml                  servicios, redes, volúmenes y límites de recursos
infrastructure/               Dockerfiles, inicializadores (PostgreSQL, SILO, RabbitMQ, Airflow) y configuración
orchestration/airflow/dags/   DAGs (por ahora solo una prueba de humo no productiva)
src/avanta_data/              paquete de la plataforma: configuración, almacenamiento, logging, serving, workers
migrations/                   Alembic para avanta_analytics (sin revisiones todavía)
scripts/                      generación de .env, sincronización de restricciones e inventario S3
tests/                        pruebas estáticas y de infraestructura
docs/                         informes y decisiones de arquitectura (ADR)
```

## Seguridad

- Los secretos viven solo en `.env`, que git ignora. Nunca en el código, en las imágenes ni en
  la documentación.
- Cada servicio usa su propia cuenta con privilegios mínimos (PostgreSQL, SILO y RabbitMQ).
- `tests/test_repository.py` comprueba que ningún valor secreto de `.env` aparezca en los
  archivos del repositorio.
