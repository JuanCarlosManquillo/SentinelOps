"""Sonda de caja negra: mide una URL y envia lo observado como eventos a SentinelOps.

No lee los logs internos del sitio (eso requeriria acceso a sus servidores): lo observa
DESDE AFUERA (codigo HTTP y latencia de cada respuesta) y manda esos datos como eventos.
Si la URL empieza a fallar (5xx) o a ponerse lenta, SentinelOps lo detectara como incidente.

Uso:
    # con SentinelOps corriendo (docker compose up) y una API key con scope events:write:
    python scripts/probe_url.py https://ejemplo.com --times 90 --api-key <clave>
    # o: $env:SENTINELOPS_API_KEY = "<clave>"; python scripts/probe_url.py https://ejemplo.com

Luego corre el worker para analizar y consulta /api/v1/incidents.
"""

from __future__ import annotations

import argparse
import os
import re
import time
import uuid
from datetime import UTC, datetime

import httpx


def _service_name(url: str) -> str:
    # Derivamos un nombre de servicio valido a partir del host de la URL.
    host = httpx.URL(url).host or "sitio"
    name = re.sub(r"[^a-z0-9._-]", "-", host.lower()).strip("-")
    return name[:64] or "sitio"


def _build_event(service: str, status: int, latency_ms: float) -> dict[str, object]:
    is_error = status >= 500
    return {
        "event_id": f"probe-{service}-{uuid.uuid4().hex[:12]}",
        "service": service,
        "kind": "http_error" if is_error else "log",
        "severity": "error" if is_error else "info",
        "occurred_at": datetime.now(UTC).isoformat(),
        "message": f"GET respondio {status}",
        "attributes": {"http.status_code": status, "latency_ms": round(latency_ms, 1)},
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="probe_url")
    parser.add_argument("url", help="URL a sondear (http/https)")
    parser.add_argument("--api", default="http://127.0.0.1:8000", help="base de SentinelOps")
    parser.add_argument("--api-key", default=os.environ.get("SENTINELOPS_API_KEY", ""))
    parser.add_argument("--service", default=None, help="nombre del servicio (defecto: el host)")
    parser.add_argument("--times", type=int, default=90, help="cuantas veces sondear")
    parser.add_argument("--interval", type=float, default=1.0, help="segundos entre sondeos")
    parser.add_argument("--timeout", type=float, default=5.0, help="timeout de cada GET")
    parser.add_argument("--dry-run", action="store_true", help="solo sondea, no envia eventos")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    if not args.dry_run and not args.api_key:
        raise SystemExit("Falta la API key: usa --api-key o la variable SENTINELOPS_API_KEY")

    service = args.service or _service_name(args.url)
    events: list[dict[str, object]] = []
    print(f"Sondeando {args.url} como servicio '{service}' ({args.times} veces)...")
    with httpx.Client(timeout=args.timeout, follow_redirects=True) as client:
        for i in range(args.times):
            start = time.monotonic()
            try:
                status = client.get(args.url).status_code
            except httpx.HTTPError:
                status = 503  # no respondio: lo tratamos como servicio no disponible
            latency_ms = (time.monotonic() - start) * 1000
            events.append(_build_event(service, status, latency_ms))
            print(f"  {i + 1:>3}/{args.times}  status={status}  {latency_ms:7.1f} ms")
            if i + 1 < args.times:
                time.sleep(args.interval)

        if args.dry_run:
            errors = sum(1 for e in events if e["severity"] == "error")
            print(f"\n[dry-run] {len(events)} eventos ({errors} de error). No se envio nada.")
            return

        sent = 0
        for start_idx in range(0, len(events), 500):  # la API acepta <=500 por lote
            response = client.post(
                f"{args.api}/api/v1/events",
                json={"events": events[start_idx : start_idx + 500]},
                headers={"X-API-Key": args.api_key},
            )
            response.raise_for_status()
            sent += int(response.json().get("inserted", 0))
    print(f"\nEnviados {len(events)} eventos ({sent} nuevos) a {args.api}.")
    print("Ahora corre el worker y consulta /api/v1/incidents.")


if __name__ == "__main__":
    main()
