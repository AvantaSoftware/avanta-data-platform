"""Extraction layer of the Avanta data platform (pipeline stage 1).

Obtains raw records from authorised external sources (mainly SODA 2.1 datasets published on
datos.gov.co) and exposes them without persisting or transforming them.

Clean architecture; dependencies point inwards only:

    domain/          entities, value objects, privacy policy and errors (standard library only)
    application/     ports (RecordSource) and use cases (DatasetExtractor); depends on domain
    catalog/         the dataset specs, pure data built from domain entities
    infrastructure/  adapters implementing the ports: HTTP client and Socrata (SoQL) source
    api/             FastAPI interface: HTTP contracts and error translation
    config.py        environment settings (Pydantic Settings)
    runtime.py       composition root wiring configuration, adapters and use cases

Airflow tasks and Celery workers reuse the use cases through
:func:`avanta_data.extraction.runtime.extraction_session`, without FastAPI.
"""
