"""POST /api/v1/otlp/logs: recibe logs OpenTelemetry y los ingiere como eventos (RF-16).

Normaliza el cuerpo OTLP/JSON al esquema de evento y reutiliza el caso de uso de ingesta,
asi se aplican las mismas reglas (ventana temporal, redaccion, idempotencia).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from sentinelops.api.auth import Principal, require_scope
from sentinelops.api.dependencies import get_session, get_settings_dep
from sentinelops.api.schemas import IngestOut
from sentinelops.application.ingest import IngestPolicy, ingest_events
from sentinelops.config import Settings
from sentinelops.ingestion.otlp import otlp_logs_to_events
from sentinelops.persistence.repositories import SqlEventRepository

router = APIRouter(prefix="/api/v1/otlp", tags=["otlp"])


@router.post(
    "/logs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=IngestOut,
    summary="Recibir logs OpenTelemetry (OTLP/JSON)",
    description="Normaliza un cuerpo OTLP/JSON de logs al esquema de evento y lo ingiere. "
    "Requiere el scope events:write (RF-16).",
    responses={
        202: {"description": "Logs aceptados. Devuelve received, inserted y duplicates."},
        401: {},
        403: {},
        422: {"description": "Cuerpo OTLP invalido o fecha fuera de rango."},
    },
)
async def post_otlp_logs(
    principal: Annotated[Principal, Depends(require_scope("events:write"))],
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings_dep)],
    body: Annotated[dict[str, Any], Body()],
) -> IngestOut:
    events = otlp_logs_to_events(body)
    policy = IngestPolicy(
        max_future_skew=timedelta(seconds=settings.max_future_skew_seconds),
        max_age=timedelta(days=settings.max_event_age_days),
    )
    # EventRejected (fecha fuera de rango) lo traduce a 422 el manejador global.
    result = await ingest_events(
        events,
        SqlEventRepository(session, api_key_id=principal.key_id),
        now=datetime.now(UTC),
        policy=policy,
    )
    return IngestOut(
        received=result.received, inserted=result.inserted, duplicates=result.duplicates
    )
