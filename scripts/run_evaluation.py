"""Corre la evaluacion del sistema sobre varias semillas y publica el informe (RF-14).

Uso:
    python scripts/run_evaluation.py --seeds 10           # imprime media y desviacion
    python scripts/run_evaluation.py --seeds 10 --persist # ademas guarda en evaluation_runs

No se publica ninguna cifra sin dataset (RNF-15): todo sale del sintetico etiquetado.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict

from sentinelops.config import get_settings
from sentinelops.evaluation.metrics import aggregate
from sentinelops.evaluation.runner import evaluate_seeds
from sentinelops.ingestion.synthetic import ScenarioConfig
from sentinelops.persistence.database import build_engine, build_sessionmaker, create_schema
from sentinelops.persistence.repositories import SqlEvaluationRepository

# Etiquetas legibles para el informe (mismo orden que los campos de EvaluationMetrics).
_LABELS = {
    "labels": "Etiquetas",
    "detected": "Incidentes detectados",
    "precision": "Precision",
    "recall": "Recall",
    "false_positives_per_hour": "Falsos positivos/hora",
    "detection_latency_median_s": "Latencia deteccion mediana (s)",
    "detection_latency_p95_s": "Latencia deteccion p95 (s)",
    "cause_top1": "Acierto causa top-1",
    "cause_top3": "Acierto causa top-3",
    "evidence_support": "Respaldo de evidencias",
}


async def _persist(seeds: list[int], results: list[object], config: ScenarioConfig) -> None:
    settings = get_settings()
    engine = build_engine(settings.database_url.get_secret_value())
    if settings.auto_create_schema:
        await create_schema(engine)
    config_dict = {
        "minutes": config.minutes,
        "services": list(config.services),
        "requests_per_minute": config.requests_per_minute,
        "window_seconds": settings.window_seconds,
    }
    async with build_sessionmaker(engine)() as session:
        repo = SqlEvaluationRepository(session)
        for seed, metrics in zip(seeds, results, strict=True):
            await repo.add(seed, config_dict, asdict(metrics))  # type: ignore[arg-type]
    await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="run_evaluation")
    parser.add_argument("--seeds", type=int, default=10, help="cuantas semillas evaluar")
    parser.add_argument("--base-seed", type=int, default=42)
    parser.add_argument("--persist", action="store_true", help="guardar en evaluation_runs")
    args = parser.parse_args()

    seeds = [args.base_seed + i for i in range(args.seeds)]
    results = evaluate_seeds(seeds)
    summary = aggregate(results)

    print(f"Evaluacion sobre {len(seeds)} semillas (desde {args.base_seed})\n")
    for field, label in _LABELS.items():
        mean, stdev = summary[field]
        print(f"  {label:<32} {mean:8.3f}  +/- {stdev:.3f}")

    if args.persist:
        asyncio.run(_persist(seeds, results, ScenarioConfig()))
        print("\nGuardado en la tabla evaluation_runs.")


if __name__ == "__main__":
    main()
