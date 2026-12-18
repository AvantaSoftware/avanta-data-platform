"""`python -m avanta_data.serving`: starts uvicorn with the environment configuration."""

import uvicorn

from avanta_data.config.settings import get_settings
from avanta_data.observability.logging import configure_logging
from avanta_data.serving.app import create_app


def main() -> None:
    settings = get_settings()
    configure_logging(
        service=settings.app.service_name,
        level=settings.logging.level,
        fmt=settings.logging.format,
    )
    uvicorn.run(
        create_app(settings),
        host=settings.serving_api.host,
        port=settings.serving_api.port,
        log_config=None,          # uvicorn uses the structured logging already configured
        proxy_headers=False,
        server_header=False,
        timeout_graceful_shutdown=20,
    )


if __name__ == "__main__":
    main()
