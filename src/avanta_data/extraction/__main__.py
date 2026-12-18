"""``python -m avanta_data.extraction``: run the extraction API locally with uvicorn."""

import uvicorn

from avanta_data.config.settings import get_settings
from avanta_data.extraction.api.app import create_app
from avanta_data.extraction.config import get_extraction_settings
from avanta_data.observability.logging import configure_logging


def main() -> None:
    """Configure structured logging and serve the extraction API."""
    platform = get_settings()
    configure_logging(
        service="avanta-data-extraction",
        level=platform.logging.level,
        fmt=platform.logging.format,
    )
    config = get_extraction_settings()
    uvicorn.run(
        create_app(config),
        host=config.api.host,
        port=config.api.port,
        log_config=None,
        proxy_headers=False,
        server_header=False,
        timeout_graceful_shutdown=20,
    )


if __name__ == "__main__":
    main()
