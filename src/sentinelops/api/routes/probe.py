"""POST /api/v1/probe: sonda una URL desde el servidor y crea el incidente (demo).

El sondeo corre en segundo plano (tarda lo que dure la ventana), ingiere los eventos y
dispara un analisis; luego el incidente aparece en la lista. El navegador no puede hacer
esto directo (CORS), por eso lo hace el backend.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sentinelops.api.auth import Principal, require_scope
from sentinelops.api.dependencies import get_settings_dep
from sentinelops.api.schemas import ProbeIn, ProbeOut
from sentinelops.application.analyze import Pipeline
from sentinelops.application.ingest import IngestPolicy, ingest_events
from sentinelops.bootstrap import build_pipeline
from sentinelops.config import Settings
from sentinelops.ingestion.web_probe import is_public_http_url, probe_events, service_name
from sentinelops.persistence.repositories import SqlEventRepository
from sentinelops.worker import analyze_pending

router = APIRouter(prefix="/api/v1/probe", tags=["probe"])


async def _probe_and_analyze(
    sessionmaker: async_sessionmaker[AsyncSession],
    pipeline: Pipeline,
    settings: Settings,
    url: str,
    service: str,
    samples: int,
    interval: float,
    api_key_id: uuid.UUID | None,
) -> None:
    events = await probe_events(url, service, samples, interval)
    policy = IngestPolicy(
        max_future_skew=timedelta(seconds=settings.max_future_skew_seconds),
        max_age=timedelta(days=settings.max_event_age_days),
    )
    async with sessionmaker() as session:
        await ingest_events(
            events,
            SqlEventRepository(session, api_key_id=api_key_id),
            now=datetime.now(UTC),
            policy=policy,
        )
    # Con los eventos dentro, analizamos de una vez para que el incidente aparezca.
    async with sessionmaker() as session:
        await analyze_pending(session, pipeline, settings.window_seconds)


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ProbeOut,
    summary="Monitorear una URL",
    description="Sonda una URL publica desde el servidor y, con lo observado, crea un "
    "incidente si falla o se pone lenta. Requiere el scope events:write.",
    responses={
        202: {"description": "Monitoreo iniciado en segundo plano."},
        401: {},
        403: {},
        422: {"description": "URL no permitida (solo http/https publico)."},
    },
)
async def start_probe(
    body: ProbeIn,
    principal: Annotated[Principal, Depends(require_scope("events:write"))],
    settings: Annotated[Settings, Depends(get_settings_dep)],
    request: Request,
    background: BackgroundTasks,
) -> ProbeOut:
    if not is_public_http_url(body.url):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="URL no permitida: usa una direccion http/https publica",
        )
    service = service_name(body.url)
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    background.add_task(
        _probe_and_analyze,
        sessionmaker,
        build_pipeline(settings),
        settings,
        body.url,
        service,
        body.samples,
        body.interval_seconds,
        principal.key_id,
    )
    return ProbeOut(accepted=True, service=service, samples=body.samples)
