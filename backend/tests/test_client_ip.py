"""La IP para el límite de login sale de X-Forwarded-For (nginx), no de la IP del proxy."""
from starlette.requests import Request

from app.api.common import client_ip


def _req(headers):
    return Request({"type": "http", "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()], "client": ("172.18.0.5", 1234)})


def test_client_ip_uses_forwarded_for():
    assert client_ip(_req({"X-Forwarded-For": "203.0.113.9"})) == "203.0.113.9"
    assert client_ip(_req({})) == "172.18.0.5"
