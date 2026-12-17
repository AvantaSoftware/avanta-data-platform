"""Data Serving (perfil `serving`): salud y verificación de identidad de solo lectura.

Requiere `docker compose --profile serving up -d data-serving`; si el servicio no
está levantado, la prueba se omite (no se da por superada).
"""

from __future__ import annotations

import httpx
import pytest

pytestmark = pytest.mark.infra


@pytest.fixture(scope="module")
def serving_url(env) -> str:
    url = f"http://127.0.0.1:{env['SERVING_API_HOST_PORT']}"
    try:
        httpx.get(f"{url}/health", timeout=3)
    except httpx.TransportError:
        pytest.skip("data-serving no está en ejecución (perfil serving)")
    return url


def test_liveness(serving_url):
    response = httpx.get(f"{serving_url}/health", timeout=5)
    assert response.status_code == 200
    assert "server" not in {h.lower() for h in response.headers}


def test_readiness_verifies_read_only_identity(serving_url):
    response = httpx.get(f"{serving_url}/health/ready", timeout=10)
    assert response.status_code == 200, response.text


def test_no_business_endpoints_exposed(serving_url):
    # Fase cero: sólo endpoints de salud; la documentación interactiva sólo en desarrollo.
    assert httpx.get(f"{serving_url}/api", timeout=5).status_code == 404
