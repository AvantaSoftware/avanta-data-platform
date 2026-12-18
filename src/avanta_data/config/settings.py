"""Centralised platform configuration (Pydantic Settings).

Single responsibility: declare the parameters, read them from the environment and validate types
and formats. Checks against the real infrastructure (e.g. that a connection points to the right
database and role) live in `avanta_data.storage.postgres.checks`, not here.

Where values come from:
- Always: the process environment variables (Compose, the orchestrator or the secrets manager).
- Only when explicitly requested: a dotenv file, through `get_settings(env_file=...)`.
  `.env` is never read implicitly: its presence must not change behaviour.

Deployment values (hosts, ports, names, credentials) have NO default: their only source is the
environment (`.env` locally, documented in `.env.example`). Only behaviour settings have defaults.

Each container receives only the credentials it uses: the workers get the processing ones
(ANALYTICS_DB_*, processing S3_*) and Data Serving the read-only ones (SERVING_DB_*, read-only
S3_*). The backend database (avanta_core) is deliberately absent.

Origin: `avanta_data.core.settings` from version 0.1.0, kept and extended.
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
    """Connection to one logical database of the shared PostgreSQL instance."""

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
    """avanta_analytics with the processing role (owner of the database)."""

    model_config = SettingsConfigDict(env_prefix="ANALYTICS_DB_", extra="ignore")


class ServingDatabaseSettings(DatabaseSettings):
    """avanta_analytics with the read-only role of the Data Serving API."""

    model_config = SettingsConfigDict(env_prefix="SERVING_DB_", extra="ignore")


class ObjectStorageSettings(BaseSettings):
    """S3 access to MinIO with the service account of the container (never the root account)."""

    model_config = SettingsConfigDict(env_prefix="S3_", extra="ignore")

    endpoint_url: str = Field(min_length=1)
    access_key: str = Field(min_length=1)
    secret_key: SecretStr
    region: str = "us-east-1"
    # Checksum algorithm the client computes and MinIO validates on every write.
    checksum_algorithm: Literal["SHA256", "CRC32", "CRC32C"] = "SHA256"
    connect_timeout_s: int = Field(default=5, gt=0)
    read_timeout_s: int = Field(default=60, gt=0)
    max_attempts: int = Field(default=5, gt=0)


class ServingAPISettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SERVING_API_", extra="ignore")

    host: str = Field(min_length=1)
    port: int = Field(gt=0, lt=65536)


class Settings:
    """Single access point. Each group is validated the first time it is used, so a service only
    needs the variables of the groups it actually consumes."""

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
