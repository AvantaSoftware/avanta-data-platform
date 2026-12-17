"""Configuración centralizada de la plataforma (Pydantic Settings).

Responsabilidad única: declarar los parámetros, leerlos del entorno y validar tipos y formatos.
Las comprobaciones contra la infraestructura real (p. ej. que una conexión apunte a la base y al
rol correctos) viven en `avanta_data.storage.postgres.checks`, no aquí.

De dónde salen los valores:
- Siempre: variables de entorno del proceso (Compose, el orquestador o el gestor de secretos).
- Solo si se pide explícitamente: un archivo dotenv, vía `get_settings(env_file=...)`.
  No hay lectura implícita de `.env`: su presencia no debe cambiar el comportamiento.

Los valores de despliegue (hosts, puertos, nombres, credenciales) NO tienen valor por defecto:
su única fuente es el entorno (`.env` en local, documentado en `.env.example`). Solo los ajustes
de comportamiento tienen valor por defecto.

Cada contenedor recibe únicamente las credenciales que usa: los workers reciben las de
procesamiento (ANALYTICS_DB_*, S3_* de procesamiento) y Data Serving las de solo lectura
(SERVING_DB_*, S3_* de lectura). La base del backend (avanta_core) no aparece a propósito.

Origen: `avanta_data.core.settings` de la versión 0.1.0, conservado y ampliado.
"""

from functools import cached_property, lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    service_name: str = Field(default="avanta-data", min_length=1)


class LoggingSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LOG_", extra="ignore")

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    format: Literal["json", "console"] = "json"


class DatabaseSettings(BaseSettings):
    """Conexión a una base lógica de la instancia PostgreSQL compartida."""

    host: str = Field(validation_alias="POSTGRES_HOST", min_length=1)
    port: int = Field(validation_alias="POSTGRES_PORT", gt=0, lt=65536)
    name: str = Field(min_length=1)
    user: str = Field(min_length=1)
    password: SecretStr
    connect_timeout_s: int = Field(default=5, gt=0)
    pool_size: int = Field(default=5, gt=0)

    @property
    def url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.user,
            password=self.password.get_secret_value(),
            host=self.host,
            port=self.port,
            database=self.name,
        )


class AnalyticsDatabaseSettings(DatabaseSettings):
    """avanta_analytics con el rol de procesamiento (propietario de la base)."""

    model_config = SettingsConfigDict(env_prefix="ANALYTICS_DB_", extra="ignore")


class ServingDatabaseSettings(DatabaseSettings):
    """avanta_analytics con el rol de solo lectura de la Data Serving API."""

    model_config = SettingsConfigDict(env_prefix="SERVING_DB_", extra="ignore")


class ObjectStorageSettings(BaseSettings):
    """Acceso S3 a MinIO con la cuenta de servicio del contenedor (nunca la cuenta root)."""

    model_config = SettingsConfigDict(env_prefix="S3_", extra="ignore")

    endpoint_url: str = Field(min_length=1)
    access_key: str = Field(min_length=1)
    secret_key: SecretStr
    region: str = "us-east-1"
    # Algoritmo de suma de verificación que el cliente calcula y MinIO valida en cada escritura.
    checksum_algorithm: Literal["SHA256", "CRC32", "CRC32C"] = "SHA256"
    connect_timeout_s: int = Field(default=5, gt=0)
    read_timeout_s: int = Field(default=60, gt=0)
    max_attempts: int = Field(default=5, gt=0)


class ServingAPISettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SERVING_API_", extra="ignore")

    host: str = Field(min_length=1)
    port: int = Field(gt=0, lt=65536)


class Settings:
    """Punto único de acceso. Cada grupo se valida la primera vez que se usa, así un servicio
    solo necesita las variables de los grupos que realmente consume."""

    def __init__(self, env_file: Path | None = None) -> None:
        self._env_file = env_file

    def _load[T: BaseSettings](self, group: type[T]) -> T:
        return group(_env_file=self._env_file)

    @cached_property
    def app(self) -> AppSettings:
        return self._load(AppSettings)

    @cached_property
    def logging(self) -> LoggingSettings:
        return self._load(LoggingSettings)

    @cached_property
    def analytics_db(self) -> AnalyticsDatabaseSettings:
        return self._load(AnalyticsDatabaseSettings)

    @cached_property
    def serving_db(self) -> ServingDatabaseSettings:
        return self._load(ServingDatabaseSettings)

    @cached_property
    def object_storage(self) -> ObjectStorageSettings:
        return self._load(ObjectStorageSettings)

    @cached_property
    def serving_api(self) -> ServingAPISettings:
        return self._load(ServingAPISettings)


@lru_cache
def get_settings(env_file: Path | None = None) -> Settings:
    return Settings(env_file)
