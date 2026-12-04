"""Normaliza logs OpenTelemetry (OTLP/JSON) al esquema de evento (RF-16).

Funcion pura: traduce la estructura resourceLogs -> scopeLogs -> logRecords a
objetos Event del dominio. La ingesta y persistencia las hace el caso de uso de siempre.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sentinelops.domain.models import Event, EventKind, Severity

_NANOS_PER_SECOND = 1_000_000_000


def _severity_from_otlp(number: int) -> Severity:
    # severityNumber de OTLP (1-24) a nuestra escala; se agrupa por tramos.
    if number >= 21:
        return Severity.CRITICAL
    if number >= 17:
        return Severity.ERROR
    if number >= 13:
        return Severity.WARNING
    if number >= 9:
        return Severity.INFO
    return Severity.DEBUG


def _any_value(value: Mapping[str, Any]) -> str | int | float | bool | None:
    # OTLP envuelve cada valor segun su tipo; intValue viene como texto.
    if "stringValue" in value:
        return str(value["stringValue"])
    if "intValue" in value:
        return int(value["intValue"])
    if "doubleValue" in value:
        return float(value["doubleValue"])
    if "boolValue" in value:
        return bool(value["boolValue"])
    return None


def _attributes(raw: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for item in raw:
        key = item.get("key")
        value = item.get("value")
        if isinstance(key, str) and isinstance(value, Mapping):
            result[key] = _any_value(value)
    return result


def otlp_logs_to_events(payload: Mapping[str, Any]) -> list[Event]:
    """Convierte un cuerpo OTLP/JSON de logs en eventos del dominio."""
    events: list[Event] = []
    for resource_log in payload.get("resourceLogs", []):
        resource = resource_log.get("resource", {})
        resource_attrs = _attributes(resource.get("attributes", []))
        service = str(resource_attrs.get("service.name", "unknown"))
        for scope_log in resource_log.get("scopeLogs", []):
            for index, record in enumerate(scope_log.get("logRecords", [])):
                nano = record.get("timeUnixNano")
                if nano is None:
                    continue  # sin marca de tiempo no podemos ubicarlo en una ventana
                occurred_at = datetime.fromtimestamp(int(nano) / _NANOS_PER_SECOND, tz=UTC)
                attributes = _attributes(record.get("attributes", []))
                status = attributes.get("http.status_code")
                is_http_error = isinstance(status, int) and status >= 500
                body = record.get("body", {})
                message = str(body.get("stringValue", "")) if isinstance(body, Mapping) else ""
                trace_id = record.get("traceId")
                events.append(
                    Event(
                        event_id=str(attributes.get("event.id") or f"{service}-{nano}-{index}"),
                        service=service,
                        kind=EventKind.HTTP_ERROR if is_http_error else EventKind.LOG,
                        severity=_severity_from_otlp(int(record.get("severityNumber", 9))),
                        occurred_at=occurred_at,
                        message=message,
                        attributes=attributes,
                        trace_id=str(trace_id) if trace_id else None,
                    )
                )
    return events
