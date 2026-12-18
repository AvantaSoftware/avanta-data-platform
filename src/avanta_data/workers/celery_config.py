"""Celery configuration for the CeleryExecutor (Airflow), compatible with RabbitMQ 4.x.

Enabled with `[celery] celery_config_options = avanta_data.workers.celery_config.CELERY_CONFIG`.
It does not create a Celery application of its own: it extends the default configuration of the
Airflow provider, which still manages distributed execution.

Why: RabbitMQ 4.x rejects transient non-exclusive queues (the deprecated
`transient_nonexcl_queues` feature). Celery uses them by default for the control channel (pidbox:
ping, inspect) and for events. Declaring them exclusive keeps the same behaviour (they are deleted
with the connection) without relying on a deprecated broker feature.

Imported only inside the Airflow image (it depends on the Celery provider).
"""

from airflow.providers.celery.executors.default_celery import DEFAULT_CELERY_CONFIG

CELERY_CONFIG: dict = {
    **DEFAULT_CELERY_CONFIG,
    "control_queue_exclusive": True,
    "event_queue_exclusive": True,
}
