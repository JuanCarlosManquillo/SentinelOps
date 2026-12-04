"""Receptor OTLP: normaliza logs OpenTelemetry e ingiere eventos (RF-16)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from tests.integration.conftest import Keys

URL = "/api/v1/otlp/logs"


def _otlp_payload() -> dict[str, Any]:
    # Marca de tiempo "ahora" para pasar la ventana temporal de la ingesta.
    nano = int(datetime.now(UTC).timestamp() * 1_000_000_000)
    return {
        "resourceLogs": [
            {
                "resource": {
                    "attributes": [{"key": "service.name", "value": {"stringValue": "checkout"}}]
                },
                "scopeLogs": [
                    {
                        "logRecords": [
                            {
                                "timeUnixNano": str(nano),
                                "severityNumber": 17,
                                "body": {"stringValue": "upstream unavailable"},
                                "attributes": [
                                    {
                                        "key": "http.status_code",
                                        "value": {"intValue": "503"},
                                    }
                                ],
                            }
                        ]
                    }
                ],
            }
        ]
    }


async def test_otlp_logs_accepted_202(client: httpx.AsyncClient, keys: Keys) -> None:
    resp = await client.post(URL, json=_otlp_payload(), headers={"X-API-Key": keys.writer})
    assert resp.status_code == 202
    body = resp.json()
    assert body["received"] == 1
    assert body["inserted"] == 1


async def test_otlp_requires_write_scope(client: httpx.AsyncClient, keys: Keys) -> None:
    # keys.reader no tiene events:write -> 403.
    resp = await client.post(URL, json=_otlp_payload(), headers={"X-API-Key": keys.reader})
    assert resp.status_code == 403
