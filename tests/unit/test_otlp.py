"""Normalizacion de logs OTLP al esquema de evento (RF-16)."""

from __future__ import annotations

from datetime import UTC, datetime

from sentinelops.domain.models import EventKind, Severity
from sentinelops.ingestion.otlp import otlp_logs_to_events

_NANO = 1_000_000_000


def _payload(status_code: int, severity_number: int, nano: int) -> dict[str, object]:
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
                                "severityNumber": severity_number,
                                "body": {"stringValue": "GET /api returned 503"},
                                "attributes": [
                                    {
                                        "key": "http.status_code",
                                        "value": {"intValue": str(status_code)},
                                    }
                                ],
                            }
                        ]
                    }
                ],
            }
        ]
    }


def test_maps_record_to_event() -> None:
    nano = int(datetime(2026, 10, 1, 10, 0, tzinfo=UTC).timestamp()) * _NANO
    [event] = otlp_logs_to_events(_payload(status_code=503, severity_number=17, nano=nano))
    assert event.service == "checkout"
    assert event.kind is EventKind.HTTP_ERROR  # 503 -> error HTTP
    assert event.severity is Severity.ERROR  # severityNumber 17 -> ERROR
    assert event.attributes["http.status_code"] == 503
    assert event.occurred_at.tzinfo is not None
    assert event.message == "GET /api returned 503"


def test_record_without_timestamp_is_skipped() -> None:
    payload = {"resourceLogs": [{"scopeLogs": [{"logRecords": [{"body": {"stringValue": "x"}}]}]}]}
    assert otlp_logs_to_events(payload) == []


def test_non_5xx_log_is_not_http_error() -> None:
    nano = int(datetime(2026, 10, 1, 10, 0, tzinfo=UTC).timestamp()) * _NANO
    [event] = otlp_logs_to_events(_payload(status_code=200, severity_number=9, nano=nano))
    assert event.kind is EventKind.LOG
    assert event.severity is Severity.INFO
