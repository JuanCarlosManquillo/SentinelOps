"""API de incidentes: detalle, lista con paginacion y cambio de estado (RF-11, RF-12)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx

from sentinelops.api.auth import generate_api_key, hash_api_key
from sentinelops.persistence.models import (
    AnomalyRow,
    DeploymentRow,
    EventRow,
    HypothesisRow,
    IncidentRow,
)
from sentinelops.persistence.repositories import SqlApiKeyRepository
from tests.integration.conftest import Keys

URL = "/api/v1/incidents"


async def _key(app: object, scopes: list[str]) -> str:
    raw = generate_api_key()
    async with app.state.sessionmaker() as session:  # type: ignore[attr-defined]
        await SqlApiKeyRepository(session).create("t", hash_api_key(raw), scopes)
    return raw


async def _seed_incident(
    app: object, *, status: str = "open", service: str = "checkout", minute: int = 0
) -> uuid.UUID:
    incident_id = uuid.uuid4()
    # Fecha naive y con microsegundos en 0: evita lios de zona horaria en SQLite.

    created = datetime(2026, 10, 1, 10, 0) + timedelta(minutes=minute)  # noqa: DTZ001
    async with app.state.sessionmaker() as session:  # type: ignore[attr-defined]
        session.add(
            IncidentRow(
                id=incident_id,
                title=service,
                status=status,
                services=[service],
                started_at=created,
                created_at=created,
            )
        )
        session.add(
            HypothesisRow(
                incident_id=incident_id,
                cause="Despliegue reciente",
                confidence=0.86,
                evidence=["deployment:checkout:v2.4.1"],
                rule="recent_deployment",
                recommendation="revertir",
            )
        )
        await session.commit()
    return incident_id


async def test_get_detail_with_hypotheses(client: httpx.AsyncClient, keys: Keys) -> None:
    incident_id = await _seed_incident(client.app)  # type: ignore[attr-defined]
    resp = await client.get(f"{URL}/{incident_id}", headers={"X-API-Key": keys.reader})
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "open"
    assert data["services"] == ["checkout"]
    assert data["hypotheses"][0]["rule"] == "recent_deployment"


async def test_get_missing_is_404(client: httpx.AsyncClient, keys: Keys) -> None:
    resp = await client.get(f"{URL}/{uuid.uuid4()}", headers={"X-API-Key": keys.reader})
    assert resp.status_code == 404


async def test_read_requires_scope(client: httpx.AsyncClient, keys: Keys) -> None:
    resp = await client.get(URL, headers={"X-API-Key": keys.writer})  # sin incidents:read
    assert resp.status_code == 403


async def test_list_paginates_by_cursor(client: httpx.AsyncClient, keys: Keys) -> None:
    app = client.app  # type: ignore[attr-defined]
    for i in range(3):
        await _seed_incident(app, minute=i)
    headers = {"X-API-Key": keys.reader}

    first = (await client.get(URL, params={"limit": 2}, headers=headers)).json()
    assert len(first["items"]) == 2
    assert first["next_cursor"] is not None

    second = (
        await client.get(URL, params={"limit": 2, "cursor": first["next_cursor"]}, headers=headers)
    ).json()
    assert len(second["items"]) == 1
    assert second["next_cursor"] is None


async def test_list_filters_by_status(client: httpx.AsyncClient, keys: Keys) -> None:
    app = client.app  # type: ignore[attr-defined]
    await _seed_incident(app, status="open", minute=0)
    await _seed_incident(app, status="resolved", minute=1)
    resp = await client.get(URL, params={"status": "resolved"}, headers={"X-API-Key": keys.reader})
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["status"] == "resolved"


async def test_patch_valid_transition(client: httpx.AsyncClient) -> None:
    app = client.app  # type: ignore[attr-defined]
    incident_id = await _seed_incident(app, status="open")
    writer = await _key(app, ["incidents:write"])
    resp = await client.patch(
        f"{URL}/{incident_id}", json={"status": "investigating"}, headers={"X-API-Key": writer}
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "investigating"


async def test_patch_invalid_transition_is_409(client: httpx.AsyncClient) -> None:
    app = client.app  # type: ignore[attr-defined]
    incident_id = await _seed_incident(app, status="investigating")
    writer = await _key(app, ["incidents:write"])
    # investigating -> open no esta permitido -> 409.
    resp = await client.patch(
        f"{URL}/{incident_id}", json={"status": "open"}, headers={"X-API-Key": writer}
    )
    assert resp.status_code == 409


async def _seed_incident_with_timeline(app: object) -> uuid.UUID:
    # Incidente con un despliegue previo, una anomalia y su evento de evidencia.
    incident_id = uuid.uuid4()
    base = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
    async with app.state.sessionmaker() as session:  # type: ignore[attr-defined]
        session.add(
            IncidentRow(
                id=incident_id,
                title="checkout",
                status="open",
                services=["checkout"],
                started_at=base,
                created_at=base,
            )
        )
        session.add(
            EventRow(
                event_id="checkout-ev-1",
                service="checkout",
                kind="http_error",
                severity=40,
                occurred_at=base + timedelta(seconds=5),
                message="GET /api returned 503",
                attributes={"http.status_code": 503, "latency_ms": 1800.0},
            )
        )
        session.add(
            DeploymentRow(
                service="checkout",
                version="v2.4.1",
                deployed_at=base - timedelta(minutes=3),
            )
        )
        session.add(
            AnomalyRow(
                service="checkout",
                detector="threshold",
                signal="error_rate",
                window_start=base,
                window_end=base + timedelta(seconds=60),
                score=5.0,
                observed=0.7,
                expected=0.02,
                evidence_event_ids=["checkout-ev-1"],
                incident_id=incident_id,
            )
        )
        await session.commit()
    return incident_id


async def test_timeline_has_all_kinds_in_order(client: httpx.AsyncClient, keys: Keys) -> None:
    app = client.app  # type: ignore[attr-defined]
    incident_id = await _seed_incident_with_timeline(app)
    writer = await _key(app, ["incidents:write"])
    # Un cambio de estado para que tambien aparezca en la linea de tiempo.
    await client.patch(
        f"{URL}/{incident_id}", json={"status": "investigating"}, headers={"X-API-Key": writer}
    )

    resp = await client.get(f"{URL}/{incident_id}/timeline", headers={"X-API-Key": keys.reader})
    assert resp.status_code == 200
    body = resp.json()
    kinds = {entry["kind"] for entry in body["entries"]}
    assert {"event", "anomaly", "deployment", "status_change"} <= kinds
    moments = [entry["at"] for entry in body["entries"]]
    assert moments == sorted(moments)  # orden cronologico


async def test_timeline_missing_is_404(client: httpx.AsyncClient, keys: Keys) -> None:
    resp = await client.get(f"{URL}/{uuid.uuid4()}/timeline", headers={"X-API-Key": keys.reader})
    assert resp.status_code == 404


async def _seed_incident_with_hypothesis(app: object) -> tuple[uuid.UUID, uuid.UUID]:
    incident_id = uuid.uuid4()
    hypothesis_id = uuid.uuid4()
    base = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
    async with app.state.sessionmaker() as session:  # type: ignore[attr-defined]
        session.add(
            IncidentRow(
                id=incident_id,
                title="checkout",
                status="open",
                services=["checkout"],
                started_at=base,
                created_at=base,
            )
        )
        session.add(
            HypothesisRow(
                id=hypothesis_id,
                incident_id=incident_id,
                cause="Despliegue reciente",
                confidence=0.86,
                evidence=["deployment:checkout:v2.4.1"],
                rule="recent_deployment",
                recommendation="revertir",
            )
        )
        await session.commit()
    return incident_id, hypothesis_id


async def test_feedback_created_201(client: httpx.AsyncClient) -> None:
    app = client.app  # type: ignore[attr-defined]
    incident_id, hypothesis_id = await _seed_incident_with_hypothesis(app)
    writer = await _key(app, ["incidents:write"])
    resp = await client.post(
        f"{URL}/{incident_id}/hypotheses/{hypothesis_id}/feedback",
        json={"verdict": "correct", "author": "ana"},
        headers={"X-API-Key": writer},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["verdict"] == "correct"
    assert body["author"] == "ana"


async def test_feedback_duplicate_is_409(client: httpx.AsyncClient) -> None:
    app = client.app  # type: ignore[attr-defined]
    incident_id, hypothesis_id = await _seed_incident_with_hypothesis(app)
    writer = await _key(app, ["incidents:write"])
    url = f"{URL}/{incident_id}/hypotheses/{hypothesis_id}/feedback"
    payload = {"verdict": "incorrect", "author": "ana"}
    assert (await client.post(url, json=payload, headers={"X-API-Key": writer})).status_code == 201
    # Segunda valoracion de la misma hipotesis -> 409.
    assert (await client.post(url, json=payload, headers={"X-API-Key": writer})).status_code == 409


async def test_feedback_unknown_hypothesis_is_404(client: httpx.AsyncClient) -> None:
    app = client.app  # type: ignore[attr-defined]
    incident_id, _ = await _seed_incident_with_hypothesis(app)
    writer = await _key(app, ["incidents:write"])
    resp = await client.post(
        f"{URL}/{incident_id}/hypotheses/{uuid.uuid4()}/feedback",
        json={"verdict": "correct", "author": "ana"},
        headers={"X-API-Key": writer},
    )
    assert resp.status_code == 404


async def test_feedback_requires_write_scope(client: httpx.AsyncClient, keys: Keys) -> None:
    app = client.app  # type: ignore[attr-defined]
    incident_id, hypothesis_id = await _seed_incident_with_hypothesis(app)
    resp = await client.post(
        f"{URL}/{incident_id}/hypotheses/{hypothesis_id}/feedback",
        json={"verdict": "correct", "author": "ana"},
        headers={"X-API-Key": keys.reader},  # solo tiene incidents:read
    )
    assert resp.status_code == 403


async def test_explanation_is_deterministic(client: httpx.AsyncClient, keys: Keys) -> None:
    app = client.app  # type: ignore[attr-defined]
    incident_id, _ = await _seed_incident_with_hypothesis(app)
    resp = await client.get(f"{URL}/{incident_id}/explanation", headers={"X-API-Key": keys.reader})
    assert resp.status_code == 200
    body = resp.json()
    assert body["generated_by"] == "rules"  # el LLM esta apagado por defecto
    assert "Despliegue reciente" in body["text"]  # reformula la hipotesis sembrada


async def test_explanation_missing_is_404(client: httpx.AsyncClient, keys: Keys) -> None:
    resp = await client.get(f"{URL}/{uuid.uuid4()}/explanation", headers={"X-API-Key": keys.reader})
    assert resp.status_code == 404
