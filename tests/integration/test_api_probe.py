"""Endpoint POST /api/v1/probe: monitorear una URL desde el servidor."""

from __future__ import annotations

import httpx
import pytest

from sentinelops.domain.models import Event
from tests.integration.conftest import Keys

URL = "/api/v1/probe"


async def test_probe_accepted_202(
    client: httpx.AsyncClient, keys: Keys, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Evitamos la red real en el test: la sonda no devuelve eventos.
    async def _fake(*_args: object, **_kwargs: object) -> list[Event]:
        return []

    monkeypatch.setattr("sentinelops.api.routes.probe.probe_events", _fake)
    resp = await client.post(
        URL, json={"url": "https://example.com", "samples": 10}, headers={"X-API-Key": keys.writer}
    )
    assert resp.status_code == 202
    body = resp.json()
    assert body["accepted"] is True
    assert body["service"] == "example.com"


async def test_probe_rejects_internal_url(client: httpx.AsyncClient, keys: Keys) -> None:
    resp = await client.post(
        URL, json={"url": "http://localhost:9999"}, headers={"X-API-Key": keys.writer}
    )
    assert resp.status_code == 422


async def test_probe_requires_write_scope(client: httpx.AsyncClient, keys: Keys) -> None:
    resp = await client.post(
        URL, json={"url": "https://example.com"}, headers={"X-API-Key": keys.reader}
    )
    assert resp.status_code == 403
