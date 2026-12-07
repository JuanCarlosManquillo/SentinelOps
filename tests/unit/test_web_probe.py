"""Sonda web del servidor: validacion de URL (anti-SSRF) y nombre de servicio."""

from __future__ import annotations

import pytest

from sentinelops.ingestion.web_probe import is_public_http_url, service_name


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://httpstat.us/503",
        "https://sub.dominio.io/ruta?x=1",
    ],
)
def test_accepts_public_http_urls(url: str) -> None:
    assert is_public_http_url(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000",
        "http://127.0.0.1",
        "http://0.0.0.0",
        "http://10.0.0.5",
        "http://192.168.1.1",
        "http://169.254.169.254",  # metadata de nube: tipico objetivo SSRF
        "ftp://example.com",
        "file:///etc/passwd",
        "sin-esquema.com",
    ],
)
def test_rejects_internal_or_non_http_urls(url: str) -> None:
    assert is_public_http_url(url) is False


def test_service_name_from_host() -> None:
    assert service_name("https://httpstat.us/503") == "httpstat.us"
    assert service_name("http://MiSitio.COM:8080/x") == "misitio.com"
