"""Configuration of the extraction layer (Pydantic Settings).

Every setting has a safe default, so the extraction layer runs without any environment variable.
Values are read from the process environment only; a dotenv file is read solely when it is passed
explicitly to :func:`get_extraction_settings`, following the convention of
``avanta_data.config.settings``.

Environment variables:
    SOCRATA_BASE_URL              base URL of the Socrata domain (default https://www.datos.gov.co)
    SOCRATA_APP_TOKEN             optional application token; raises the provider throttling limits
    SOCRATA_CONNECT_TIMEOUT_S     TCP/TLS connection timeout in seconds
    SOCRATA_READ_TIMEOUT_S        read timeout in seconds (large pages can take more than 10 s)
    SOCRATA_MAX_CONCURRENCY       maximum simultaneous requests to the provider
    SOCRATA_MAX_ATTEMPTS          attempts per request, including the first one
    SOCRATA_BACKOFF_BASE_S        base delay of the exponential backoff
    SOCRATA_BACKOFF_MAX_S         maximum delay between attempts
    EXTRACTION_DEFAULT_PAGE_SIZE  records per page when the caller does not specify a limit
    EXTRACTION_MAX_PAGE_SIZE      maximum records per page accepted by the API
    EXTRACTION_EXPORT_PAGE_SIZE   records requested per page while streaming an export
    EXTRACTION_MAX_EXPORT_RECORDS maximum records returned by a single export
    EXTRACTION_API_HOST           bind address of the extraction API (local runs)
    EXTRACTION_API_PORT           port of the extraction API (local runs)
"""

from functools import cached_property, lru_cache
from pathlib import Path

from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class SocrataSettings(BaseSettings):
    """Connection, timeout, concurrency and retry settings for the Socrata provider."""

    model_config = SettingsConfigDict(env_prefix="SOCRATA_", extra="ignore")

    base_url: HttpUrl = HttpUrl("https://www.datos.gov.co")
    app_token: SecretStr | None = None
    connect_timeout_s: float = Field(default=10.0, gt=0)
    read_timeout_s: float = Field(default=120.0, gt=0)
    max_concurrency: int = Field(default=4, ge=1, le=32)
    max_connections: int = Field(default=10, ge=1)
    max_attempts: int = Field(default=4, ge=1, le=10)
    backoff_base_s: float = Field(default=0.5, ge=0)
    backoff_max_s: float = Field(default=20.0, gt=0)
    user_agent: str = Field(default="avanta-data-extraction", min_length=1)


class ExtractionSettings(BaseSettings):
    """Environment source of the use cases' ``PagingLimits``."""

    model_config = SettingsConfigDict(env_prefix="EXTRACTION_", extra="ignore")

    default_page_size: int = Field(default=1_000, ge=1)
    max_page_size: int = Field(default=10_000, ge=1, le=50_000)
    export_page_size: int = Field(default=10_000, ge=1, le=50_000)
    max_export_records: int = Field(default=1_000_000, ge=1)


class ExtractionAPISettings(BaseSettings):
    """Bind address of the extraction API when it runs locally with ``python -m``."""

    model_config = SettingsConfigDict(env_prefix="EXTRACTION_API_", extra="ignore")

    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=8010, gt=0, lt=65536)


class ExtractionConfig:
    """Single access point to the extraction settings; each group is validated on first use."""

    def __init__(self, env_file: Path | None = None) -> None:
        """Create the accessor.

        Args:
            env_file: Optional dotenv file to read in addition to the process environment.
        """
        self._env_file = env_file

    def _load[T: BaseSettings](self, group: type[T]) -> T:
        return group(_env_file=self._env_file)

    @cached_property
    def socrata(self) -> SocrataSettings:
        """Socrata provider settings."""
        return self._load(SocrataSettings)

    @cached_property
    def extraction(self) -> ExtractionSettings:
        """Paging limits."""
        return self._load(ExtractionSettings)

    @cached_property
    def api(self) -> ExtractionAPISettings:
        """Local API bind settings."""
        return self._load(ExtractionAPISettings)


@lru_cache
def get_extraction_settings(env_file: Path | None = None) -> ExtractionConfig:
    """Return the cached extraction configuration.

    Args:
        env_file: Optional dotenv file to read in addition to the process environment.

    Returns:
        The shared :class:`ExtractionConfig` instance for that ``env_file``.
    """
    return ExtractionConfig(env_file)
