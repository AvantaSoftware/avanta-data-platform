"""FastAPI dependencies of the extraction API."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Query, Request

from avanta_data.extraction.application.extractor import DatasetExtractor
from avanta_data.extraction.config import ExtractionConfig


def get_extractor(request: Request) -> DatasetExtractor:
    """Return the extractor opened by the application lifespan."""
    return request.app.state.extractor


def get_config(request: Request) -> ExtractionConfig:
    """Return the configuration the application was created with."""
    return request.app.state.config


Extractor = Annotated[DatasetExtractor, Depends(get_extractor)]
Config = Annotated[ExtractionConfig, Depends(get_config)]

FilterQuery = Annotated[
    list[str],
    Query(
        alias="filter",
        description=(
            "Source-side filter as 'name:value'. Repeat the parameter to combine filters (AND) or "
            "to give several values to the same equality filter (IN). Dates use ISO 8601 "
            "(YYYY-MM-DD); '_from' bounds are inclusive and '_to' bounds exclusive. "
            "GET /v1/sources/{source_id} lists the filters of each source."
        ),
        examples=["contract_type:Obra", "signed_from:2025-01-01"],
    ),
]
