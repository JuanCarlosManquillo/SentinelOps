"""Prueba de carga de la ingesta (RNF-05, RNF-06).

No se ejecuta en CI: necesita la API corriendo y Locust instalado. Es el esqueleto
para medir p95 de latencia y eventos/segundo sostenidos contra un entorno real.

Uso:
    pip install -e ".[load]"
    # en otra terminal: docker compose up  (API en http://127.0.0.1:8000)
    $env:SENTINELOPS_LOAD_API_KEY = "<clave con scope events:write>"
    locust -f tests/load/locustfile.py --host http://127.0.0.1:8000
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

from locust import HttpUser, between, task

_API_KEY = os.environ.get("SENTINELOPS_LOAD_API_KEY", "")


class IngestUser(HttpUser):
    """Cada usuario simulado manda lotes pequenos de eventos a /api/v1/events."""

    wait_time = between(0.1, 0.5)

    @task
    def post_events(self) -> None:
        now = datetime.now(UTC).isoformat()
        batch = {
            "events": [
                {
                    "event_id": f"load-{uuid.uuid4()}",
                    "service": "checkout",
                    "kind": "http_error",
                    "severity": "error",
                    "occurred_at": now,
                    "attributes": {"http.status_code": 503, "latency_ms": 1200},
                }
            ]
        }
        self.client.post(
            "/api/v1/events",
            json=batch,
            headers={"X-API-Key": _API_KEY},
            name="POST /api/v1/events",
        )
