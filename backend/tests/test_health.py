"""Mocked foundation endpoint tests; live tests belong in a credentialed environment."""

import asyncio
import json
from typing import Any

from app.main import app
from app.routes import health as health_module



def request(path: str) -> tuple[int, dict[str, Any]]:
    """Exercise the ASGI app with a small dependency-free ASGI harness."""
    async def _request() -> tuple[int, dict[str, Any]]:
        messages: list[dict[str, Any]] = []

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: dict[str, Any]) -> None:
            messages.append(message)

        await app(
            {"type": "http", "method": "GET", "path": path, "query_string": b"", "headers": [],
             "scheme": "http", "server": ("test", 80), "client": ("test", 1234), "root_path": "", "http_version": "1.1"},
            receive,
            send,
        )
        body = next(message["body"] for message in messages if message["type"] == "http.response.body")
        status = next(message["status"] for message in messages if message["type"] == "http.response.start")
        return status, json.loads(body)

    return asyncio.run(asyncio.wait_for(_request(), timeout=5))


def test_root_endpoint() -> None:
    status, payload = request("/")
    assert status == 200
    assert payload == {"message": "ComplaintOS API is running", "version": "1.0.0"}


def test_application_name() -> None:
    assert app.title == "ComplaintOS API"


def test_frontend_loopback_origin_supports_cors_preflight() -> None:
    async def _request() -> tuple[int, dict[str, str]]:
        messages: list[dict[str, Any]] = []

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: dict[str, Any]) -> None:
            messages.append(message)

        await app(
            {
                "type": "http",
                "method": "OPTIONS",
                "path": "/complaints",
                "query_string": b"limit=100",
                "headers": [
                    (b"origin", b"http://127.0.0.1:5173"),
                    (b"access-control-request-method", b"GET"),
                    (b"access-control-request-headers", b"content-type"),
                ],
                "scheme": "http",
                "server": ("test", 80),
                "client": ("test", 1234),
                "root_path": "",
                "http_version": "1.1",
            },
            receive,
            send,
        )
        response = next(message for message in messages if message["type"] == "http.response.start")
        headers = {key.decode(): value.decode() for key, value in response["headers"]}
        return response["status"], headers

    status, headers = asyncio.run(asyncio.wait_for(_request(), timeout=5))
    assert status == 200
    assert headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_health_endpoint_reports_all_services_without_credentials(monkeypatch) -> None:
    monkeypatch.setattr(health_module, "test_supabase_connection", lambda: {"status": "not_configured"})
    monkeypatch.setattr(health_module, "test_groq_connection", lambda: {"status": "not_configured"})
    monkeypatch.setattr(health_module, "test_hindsight_connection", lambda: {"status": "not_configured"})
    monkeypatch.setattr(health_module, "async_test_hindsight_connection", lambda: _async_status("not_configured"))
    status, payload = request("/health")
    assert status == 200
    assert payload["app"]["status"] == "connected"
    assert {"supabase", "groq", "hindsight"}.issubset(payload)
    assert "API_KEY" not in str(payload)


def test_health_endpoint_handles_unavailable_services(monkeypatch) -> None:
    for name in ("test_supabase_connection", "test_groq_connection", "test_hindsight_connection"):
        monkeypatch.setattr(health_module, name, lambda: {"status": "disconnected"})
    monkeypatch.setattr(health_module, "async_test_hindsight_connection", lambda: _async_status("disconnected"))
    status, payload = request("/health")
    assert status == 200
    assert all(payload[name]["status"] == "disconnected" for name in ("supabase", "groq", "hindsight"))


def test_health_endpoint_reports_safe_statuses(monkeypatch) -> None:
    monkeypatch.setattr(health_module, "test_supabase_connection", lambda: {"status": "not_configured"})
    monkeypatch.setattr(health_module, "test_groq_connection", lambda: {"status": "not_configured"})
    monkeypatch.setattr(health_module, "test_hindsight_connection", lambda: {"status": "not_configured"})
    monkeypatch.setattr(health_module, "async_test_hindsight_connection", lambda: _async_status("not_configured"))
    status, payload = request("/health")
    assert status == 200
    assert all(payload[name]["status"] == "not_configured" for name in ("supabase", "groq", "hindsight"))


async def _async_status(status: str) -> dict[str, str]:
    return {"status": status}
