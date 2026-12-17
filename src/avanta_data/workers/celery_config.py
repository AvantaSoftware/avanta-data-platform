"""Configuración de Celery para CeleryExecutor (Airflow), compatible con RabbitMQ 4.x.

Se activa con `[celery] celery_config_options = avanta_data.workers.celery_config.CELERY_CONFIG`.
No crea una aplicación Celery propia: extiende la configuración por defecto del proveedor de
Airflow, que sigue siendo quien administra la ejecución distribuida.

Por qué: RabbitMQ 4.x rechaza las colas transitorias no exclusivas (feature
`transient_nonexcl_queues`, obsoleta). Celery las usa por defecto para el canal de control
(pidbox: ping, inspect) y para eventos. Declararlas como exclusivas mantiene el mismo
comportamiento (se eliminan con la conexión) sin depender de una función obsoleta del broker.

Solo se importa dentro de la imagen de Airflow (depende del proveedor Celery).
"""

from airflow.providers.celery.executors.default_celery import DEFAULT_CELERY_CONFIG

CELERY_CONFIG: dict = {
    **DEFAULT_CELERY_CONFIG,
    "control_queue_exclusive": True,
    "event_queue_exclusive": True,
}
