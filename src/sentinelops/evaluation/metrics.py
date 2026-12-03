"""Metricas de evaluacion del sistema (RF-14).

Funciones puras: comparan los incidentes detectados con las etiquetas (verdad de
referencia del dataset sintetico) y calculan las metricas de la seccion 10 del diseno.
No publican ninguna cifra sin dataset (RNF-15).
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass, fields
from math import ceil

from sentinelops.domain.models import Incident
from sentinelops.ingestion.synthetic import IncidentLabel


def _matches(incident: Incident, label: IncidentLabel) -> bool:
    # Coincidencia: mismo servicio e inicio del incidente dentro del intervalo etiquetado.
    return label.service in incident.services and label.start <= incident.started_at < label.end


def _p95(values: Sequence[float]) -> float:
    # Rango mas cercano, igual criterio que el p95 del detector por umbral.
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, ceil(0.95 * len(ordered)))
    return ordered[rank - 1]


@dataclass(frozen=True, slots=True)
class EvaluationMetrics:
    labels: int
    detected: int
    precision: float
    recall: float
    false_positives_per_hour: float
    detection_latency_median_s: float
    detection_latency_p95_s: float
    cause_top1: float
    cause_top3: float
    evidence_support: float


def evaluate(
    incidents: Sequence[Incident],
    labels: Sequence[IncidentLabel],
    known_evidence: set[str],
    simulated_hours: float,
) -> EvaluationMetrics:
    """Calcula las metricas de una corrida (una semilla) sobre el dataset."""
    detected = len(incidents)
    label_count = len(labels)

    # Un incidente es verdadero positivo si coincide con alguna etiqueta.
    true_positives = sum(1 for inc in incidents if any(_matches(inc, lb) for lb in labels))
    precision = true_positives / detected if detected else 0.0

    matched_labels = 0
    latencies: list[float] = []
    top1 = 0
    top3 = 0
    for label in labels:
        matching = [inc for inc in incidents if _matches(inc, label)]
        if not matching:
            continue
        matched_labels += 1
        first = min(matching, key=lambda inc: inc.started_at)
        latencies.append((first.started_at - label.start).total_seconds())
        # Acierto de causa: la causa etiquetada aparece en las evidencias de la hipotesis.
        if first.hypotheses and label.root_cause in first.hypotheses[0].evidence:
            top1 += 1
        if label.root_cause in {e for h in first.hypotheses[:3] for e in h.evidence}:
            top3 += 1
    recall = matched_labels / label_count if label_count else 0.0

    false_positives = detected - true_positives
    fp_per_hour = false_positives / simulated_hours if simulated_hours else 0.0

    # Respaldo de evidencias: toda evidencia debe existir en el dataset (debe dar 1.0).
    all_hypotheses = [h for inc in incidents for h in inc.hypotheses]
    supported = sum(1 for h in all_hypotheses if set(h.evidence) <= known_evidence)
    evidence_support = supported / len(all_hypotheses) if all_hypotheses else 1.0

    return EvaluationMetrics(
        labels=label_count,
        detected=detected,
        precision=precision,
        recall=recall,
        false_positives_per_hour=fp_per_hour,
        detection_latency_median_s=statistics.median(latencies) if latencies else 0.0,
        detection_latency_p95_s=_p95(latencies),
        cause_top1=top1 / label_count if label_count else 0.0,
        cause_top3=top3 / label_count if label_count else 0.0,
        evidence_support=evidence_support,
    )


def aggregate(results: Sequence[EvaluationMetrics]) -> dict[str, tuple[float, float]]:
    """Media y desviacion de cada metrica sobre varias semillas (RF-14)."""
    summary: dict[str, tuple[float, float]] = {}
    for field in fields(EvaluationMetrics):
        values = [float(getattr(r, field.name)) for r in results]
        mean = statistics.fmean(values) if values else 0.0
        stdev = statistics.stdev(values) if len(values) > 1 else 0.0
        summary[field.name] = (mean, stdev)
    return summary
