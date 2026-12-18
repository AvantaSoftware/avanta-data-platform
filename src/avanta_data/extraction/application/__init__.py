"""Application layer: ports and use cases of the extraction.

Depends only on the domain layer. Infrastructure adapters implement the ports declared here, and
interfaces (the FastAPI API, future Airflow tasks or Celery workers) call the use cases.
"""
