"""Sonda de caja negra del lado del servidor: mide una URL y la vuelve eventos.

Observa una URL desde afuera (codigo HTTP y latencia) y genera eventos del dominio.
Es server-side a proposito: el navegador no puede sondear otros dominios (CORS).
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx

from sentinelops.domain.models import Event, EventKind, Severity

# "localhost" es el unico nombre (no-IP) que bloqueamos; las IP internas las detecta
# ipaddress por sus propiedades (loopback, privada, enlace-local, no especificada 0.0.0.0...).
_PRIVATE_HOSTNAMES = {"localhost"}


def is_public_http_url(url: str) -> bool:
    """True solo si es http/https hacia un host que no es interno (mitiga SSRF)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in _PRIVATE_HOSTNAMES:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True  # es un nombre de dominio, no una IP interna: lo aceptamos
    return not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified
    )


def service_name(url: str) -> str:
    # Nombre de servicio valido a partir del host de la URL.
    host = urlparse(url).hostname or "sitio"
    name = re.sub(r"[^a-z0-9._-]", "-", host.lower()).strip("-")
    return name[:64] or "sitio"


def _event(service: str, status: int, latency_ms: float) -> Event:
    is_error = status >= 500
    return Event(
        event_id=f"probe-{service}-{uuid.uuid4().hex[:12]}",
        service=service,
        kind=EventKind.HTTP_ERROR if is_error else EventKind.LOG,
        severity=Severity.ERROR if is_error else Severity.INFO,
        occurred_at=datetime.now(UTC),
        message=f"GET respondio {status}",
        attributes={"http.status_code": status, "latency_ms": round(latency_ms, 1)},
    )


async def probe_events(
    url: str, service: str, samples: int, interval: float, timeout: float = 5.0
) -> list[Event]:
    """Sondea la URL `samples` veces, espaciadas `interval` s, y devuelve los eventos."""
    events: list[Event] = []
    loop = asyncio.get_event_loop()
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        for index in range(samples):
            start = loop.time()
            try:
                status = (await client.get(url)).status_code
            except httpx.HTTPError:
                status = 503  # no respondio: lo tratamos como no disponible
            events.append(_event(service, status, (loop.time() - start) * 1000))
            if index + 1 < samples:
                await asyncio.sleep(interval)
    return events
