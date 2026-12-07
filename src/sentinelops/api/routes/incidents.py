"""GET/PATCH /api/v1/incidents - consultar y gestionar incidentes (RF-11, RF-12)."""

from __future__ import annotations

import base64
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from sentinelops.api.auth import Principal, require_scope
from sentinelops.api.dependencies import get_session, get_settings_dep
from sentinelops.api.schemas import (
    ExplanationOut,
    FeedbackIn,
    FeedbackOut,
    HypothesisOut,
    IncidentListOut,
    IncidentOut,
    IncidentPatchIn,
    IncidentSummaryOut,
    TimelineEntryOut,
    TimelineOut,
)
from sentinelops.bootstrap import build_explainer
from sentinelops.config import Settings
from sentinelops.domain.models import Anomaly, Deployment, Event
from sentinelops.persistence.models import HypothesisRow, IncidentRow, IncidentStatusChangeRow
from sentinelops.persistence.repositories import (
    SqlDeploymentRepository,
    SqlEventRepository,
    SqlIncidentRepository,
)

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])


def _to_out(row: IncidentRow, hypotheses: list[HypothesisRow]) -> IncidentOut:
    return IncidentOut(
        id=row.id,
        status=row.status,
        services=row.services,
        started_at=row.started_at,
        ended_at=row.ended_at,
        hypotheses=[
            HypothesisOut(
                id=h.id,
                cause=h.cause,
                confidence=h.confidence,
                rule=h.rule,
                recommendation=h.recommendation,
                evidence=h.evidence,
            )
            for h in hypotheses
        ],
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentOut,
    summary="Detalle de un incidente",
    description="Devuelve un incidente con sus hipotesis ordenadas por confianza.",
    responses={401: {}, 403: {}, 404: {"description": "No existe el incidente."}},
)
async def get_incident(
    incident_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_scope("incidents:read"))],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IncidentOut:
    repo = SqlIncidentRepository(session)
    row = await repo.get(incident_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="incidente no encontrado")
    return _to_out(row, await repo.hypotheses_for(incident_id))


def _to_summary(row: IncidentRow) -> IncidentSummaryOut:
    return IncidentSummaryOut(
        id=row.id,
        status=row.status,
        services=row.services,
        started_at=row.started_at,
        ended_at=row.ended_at,
    )


def _encode_cursor(row: IncidentRow) -> str:
    raw = f"{row.created_at.isoformat()}|{row.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        created_str, id_str = raw.split("|", 1)
        return datetime.fromisoformat(created_str), uuid.UUID(id_str)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "cursor invalido") from exc


@router.patch(
    "/{incident_id}",
    response_model=IncidentOut,
    summary="Cambiar el estado de un incidente",
    description="Transiciones validas: open -> investigating -> resolved y reapertura. "
    "Una transicion no permitida devuelve 409.",
    responses={
        401: {},
        403: {},
        404: {"description": "No existe el incidente."},
        409: {"description": "Transicion de estado no permitida."},
    },
)
async def patch_incident(
    incident_id: uuid.UUID,
    body: IncidentPatchIn,
    principal: Annotated[Principal, Depends(require_scope("incidents:write"))],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IncidentOut:
    repo = SqlIncidentRepository(session)
    row = await repo.update_status(incident_id, body.status)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="incidente no encontrado")
    return _to_out(row, await repo.hypotheses_for(incident_id))


@router.get(
    "",
    response_model=IncidentListOut,
    summary="Listar incidentes",
    description="Lista del mas reciente al mas antiguo, con filtro por estado y "
    "paginacion por cursor (no por offset).",
    responses={401: {}, 403: {}, 422: {}},
)
async def list_incidents(
    principal: Annotated[Principal, Depends(require_scope("incidents:read"))],
    session: Annotated[AsyncSession, Depends(get_session)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
) -> IncidentListOut:
    decoded = _decode_cursor(cursor) if cursor else None
    repo = SqlIncidentRepository(session)
    rows = await repo.list(status=status_filter, limit=limit, cursor=decoded)
    # Si vino uno de mas, hay pagina siguiente: el cursor apunta al ultimo de ESTA pagina.
    next_cursor = _encode_cursor(rows[limit - 1]) if len(rows) > limit else None
    return IncidentListOut(items=[_to_summary(r) for r in rows[:limit]], next_cursor=next_cursor)


def _aware(value: datetime) -> datetime:
    # SQLite devuelve fechas sin zona; las tratamos como UTC para poder ordenarlas.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _timeline_entries(
    anomalies: list[Anomaly],
    events: list[Event],
    deployments: list[Deployment],
    status_changes: list[IncidentStatusChangeRow],
) -> list[TimelineEntryOut]:
    entries: list[TimelineEntryOut] = []
    for event in events:
        entries.append(
            TimelineEntryOut(
                at=event.occurred_at,
                kind="event",
                summary=f"{event.service}: {event.message}"[:120],
                detail={
                    "service": event.service,
                    "http_status": event.http_status,
                    "latency_ms": event.latency_ms,
                },
            )
        )
    for anomaly in anomalies:
        entries.append(
            TimelineEntryOut(
                at=anomaly.window.start,
                kind="anomaly",
                summary=f"{anomaly.service}: {anomaly.signal} (score {anomaly.score:.1f})",
                detail={
                    "service": anomaly.service,
                    "detector": anomaly.detector,
                    "signal": anomaly.signal,
                    "observed": round(anomaly.observed, 2),
                    "expected": round(anomaly.expected, 2),
                },
            )
        )
    for deployment in deployments:
        entries.append(
            TimelineEntryOut(
                at=deployment.deployed_at,
                kind="deployment",
                summary=f"Despliegue {deployment.version} de {deployment.service}",
                detail={"service": deployment.service, "version": deployment.version},
            )
        )
    for change in status_changes:
        entries.append(
            TimelineEntryOut(
                at=_aware(change.changed_at),
                kind="status_change",
                summary=f"{change.from_status or 'nuevo'} -> {change.to_status}",
                detail={"from": change.from_status, "to": change.to_status},
            )
        )
    # Orden cronologico; el tipo desempata para una salida estable.
    entries.sort(key=lambda entry: (entry.at, entry.kind))
    return entries


@router.get(
    "/{incident_id}/timeline",
    response_model=TimelineOut,
    summary="Linea de tiempo de un incidente",
    description="Eventos de evidencia, anomalias, despliegues y cambios de estado, "
    "en orden cronologico (RF-09).",
    responses={401: {}, 403: {}, 404: {"description": "No existe el incidente."}},
)
async def get_timeline(
    incident_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_scope("incidents:read"))],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TimelineOut:
    repo = SqlIncidentRepository(session)
    incident = await repo.get(incident_id)
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="incidente no encontrado")
    anomalies = await repo.anomalies_for(incident_id)
    status_changes = await repo.status_changes_for(incident_id)
    evidence_ids = sorted({eid for a in anomalies for eid in a.evidence_ids})
    events = await SqlEventRepository(session).by_event_ids(evidence_ids)
    # Ventana amplia alrededor del inicio: capta el despliegue sospechoso previo.
    since = _aware(incident.started_at) - timedelta(hours=1)
    until = (
        _aware(incident.ended_at)
        if incident.ended_at
        else _aware(incident.started_at) + timedelta(hours=1)
    )
    deployment_repo = SqlDeploymentRepository(session)
    deployments = await deployment_repo.for_services(incident.services, since, until)
    entries = _timeline_entries(anomalies, events, deployments, status_changes)
    return TimelineOut(incident_id=incident_id, entries=entries)


@router.post(
    "/{incident_id}/hypotheses/{hypothesis_id}/feedback",
    response_model=FeedbackOut,
    status_code=status.HTTP_201_CREATED,
    summary="Valorar una hipotesis",
    description="El operador marca una hipotesis como correcta o incorrecta. "
    "Una sola valoracion por hipotesis: repetir devuelve 409 (RF-13).",
    responses={
        401: {},
        403: {},
        404: {"description": "No existe el incidente o la hipotesis."},
        409: {"description": "La hipotesis ya tiene una valoracion."},
    },
)
async def add_feedback(
    incident_id: uuid.UUID,
    hypothesis_id: uuid.UUID,
    body: FeedbackIn,
    principal: Annotated[Principal, Depends(require_scope("incidents:write"))],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> FeedbackOut:
    repo = SqlIncidentRepository(session)
    if await repo.get(incident_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="incidente no encontrado")
    hypothesis = await repo.get_hypothesis(hypothesis_id)
    if hypothesis is None or hypothesis.incident_id != incident_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="hipotesis no encontrada")
    if await repo.feedback_for(hypothesis_id) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="la hipotesis ya fue valorada")
    row = await repo.add_feedback(hypothesis_id, body.verdict, body.author)
    return FeedbackOut(
        id=row.id,
        hypothesis_id=row.hypothesis_id,
        verdict=row.verdict,
        author=row.author,
        created_at=row.created_at,
    )


@router.get(
    "/{incident_id}/explanation",
    response_model=ExplanationOut,
    summary="Explicacion del incidente",
    description="Redacta la explicacion a partir de las hipotesis ya diagnosticadas. "
    "Usa un LLM local solo si esta habilitado; si no, una redaccion determinista (RF-18).",
    responses={401: {}, 403: {}, 404: {"description": "No existe el incidente."}},
)
async def get_explanation(
    incident_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_scope("incidents:read"))],
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
) -> ExplanationOut:
    repo = SqlIncidentRepository(session)
    incident = await repo.domain_incident(incident_id)
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="incidente no encontrado")
    explanation = await build_explainer(settings).explain(incident)
    return ExplanationOut(
        incident_id=incident_id, text=explanation.text, generated_by=explanation.source
    )
