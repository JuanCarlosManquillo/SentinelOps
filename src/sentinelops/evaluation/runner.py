"""Orquestacion de la evaluacion: corre el pipeline por semilla y reune metricas (RF-14).

Pasos del diseno (6.5): generar dataset con semilla -> correr el pipeline ->
emparejar con etiquetas -> calcular metricas -> repetir con varias semillas.
"""

from __future__ import annotations

from collections.abc import Sequence

from sentinelops.evaluation.metrics import EvaluationMetrics, evaluate
from sentinelops.ingestion.synthetic import ScenarioConfig, generate
from sentinelops.worker import run_demo


def _known_evidence(config: ScenarioConfig) -> set[str]:
    # Lo que puede respaldar una hipotesis: ids de evento y referencias a despliegues.
    data = generate(config)
    known = {e.event_id for e in data.events}
    known |= {f"deployment:{d.service}:{d.version}" for d in data.deployments}
    return known


def evaluate_seed(seed: int) -> EvaluationMetrics:
    """Corre el pipeline completo sobre una semilla y devuelve sus metricas."""
    config = ScenarioConfig(seed=seed)
    data = generate(config)
    incidents = run_demo(seed=seed)
    simulated_hours = config.minutes / 60
    return evaluate(incidents, data.labels, _known_evidence(config), simulated_hours)


def evaluate_seeds(seeds: Sequence[int]) -> list[EvaluationMetrics]:
    """Evalua varias semillas (el informe agrega media y desviacion)."""
    return [evaluate_seed(seed) for seed in seeds]
