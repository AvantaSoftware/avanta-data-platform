"""RabbitMQ: usuario dedicado de Airflow, aislamiento de vhost y API de gestión."""

from __future__ import annotations

import amqp
import httpx
import pytest

pytestmark = pytest.mark.infra


def _amqp(env, user: str, password: str, vhost: str) -> amqp.Connection:
    conn = amqp.Connection(
        host=f"127.0.0.1:{env['RABBITMQ_AMQP_HOST_PORT']}",
        userid=user,
        password=password,
        virtual_host=vhost,
        connect_timeout=5,
    )
    conn.connect()
    return conn


@pytest.fixture(scope="module")
def management(env):
    with httpx.Client(
        base_url=f"http://127.0.0.1:{env['RABBITMQ_MANAGEMENT_HOST_PORT']}/api",
        auth=(env["RABBITMQ_ADMIN_USER"], env["RABBITMQ_ADMIN_PASSWORD"]),
        timeout=10,
    ) as client:
        yield client


def test_airflow_user_can_use_its_vhost(env):
    conn = _amqp(env, env["RABBITMQ_AIRFLOW_USER"], env["RABBITMQ_AIRFLOW_PASSWORD"], env["RABBITMQ_VHOST"])
    try:
        channel = conn.channel()
        queue, _, _ = channel.queue_declare(exclusive=True, auto_delete=True)
        channel.basic_publish(amqp.Message("ping"), routing_key=queue)
        message = channel.basic_get(queue, no_ack=True)
        assert message is not None and message.body == "ping"
    finally:
        conn.close()


def test_airflow_user_cannot_use_default_vhost(env):
    with pytest.raises((amqp.exceptions.AccessRefused, amqp.exceptions.NotAllowed, ConnectionError)):
        _amqp(env, env["RABBITMQ_AIRFLOW_USER"], env["RABBITMQ_AIRFLOW_PASSWORD"], "/").close()


def test_wrong_password_is_rejected(env):
    with pytest.raises((amqp.exceptions.AccessRefused, ConnectionError)):
        _amqp(env, env["RABBITMQ_AIRFLOW_USER"], "wrong-password", env["RABBITMQ_VHOST"]).close()


def test_guest_cannot_connect_remotely(env):
    with pytest.raises((amqp.exceptions.AccessRefused, ConnectionError)):
        _amqp(env, "guest", "guest", "/").close()


def test_airflow_user_has_no_management_access(env):
    response = httpx.get(
        f"http://127.0.0.1:{env['RABBITMQ_MANAGEMENT_HOST_PORT']}/api/overview",
        auth=(env["RABBITMQ_AIRFLOW_USER"], env["RABBITMQ_AIRFLOW_PASSWORD"]),
        timeout=10,
    )
    assert response.status_code == 401


def test_vhost_limits_and_policies(management, env):
    vhost = env["RABBITMQ_VHOST"]
    limits = management.get(f"/vhost-limits/{vhost}").json()
    assert limits and limits[0]["value"] == {
        "max-connections": int(env["RABBITMQ_VHOST_MAX_CONNECTIONS"]),
        "max-queues": int(env["RABBITMQ_VHOST_MAX_QUEUES"]),
    }
    policies = {p["name"]: p for p in management.get(f"/policies/{vhost}").json()}
    assert policies["avanta-consumer-timeout"]["definition"]["consumer-timeout"] == int(
        env["RABBITMQ_CONSUMER_TIMEOUT_MS"]
    )


def test_celery_queues_have_consumers(management, env):
    """Los dos workers consumen sus colas (etl y documents) en el vhost de la plataforma."""
    queues = {q["name"]: q for q in management.get(f"/queues/{env['RABBITMQ_VHOST']}").json()}
    for name in ("etl", "documents"):
        assert name in queues, f"falta la cola {name}"
        assert queues[name]["consumers"] >= 1, f"la cola {name} no tiene consumidores"
