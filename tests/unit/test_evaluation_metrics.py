"""Metricas de evaluacion (RF-14): funciones puras sobre incidentes y etiquetas."""

from __future__ import annotations

from datetime import timedelta

from sentinelops.domain.models import Confidence, Hypothesis, Incident
from sentinelops.evaluation.metrics import EvaluationMetrics, aggregate, evaluate
from sentinelops.ingestion.synthetic import IncidentLabel
from tests.factories import T0, make_anomaly


def _incident(service: str, minute: int, hypotheses: tuple[Hypothesis, ...] = ()) -> Incident:
    incident = Incident.open_from(make_anomaly(service, minute=minute))
    return incident.with_hypotheses(hypotheses) if hypotheses else incident


def _label(service: str, start_min: int, end_min: int, cause: str) -> IncidentLabel:
    return IncidentLabel(
        type="bad_deployment",
        service=service,
        start=T0 + timedelta(minutes=start_min),
        end=T0 + timedelta(minutes=end_min),
        root_cause=cause,
    )


def _hypothesis(evidence: tuple[str, ...], rule: str = "recent_deployment") -> Hypothesis:
    return Hypothesis(cause="c", confidence=Confidence(0.8), evidence=evidence, rule=rule)


def test_metrics_on_controlled_scenario() -> None:
    labels = [
        _label("checkout", 0, 5, "deployment:checkout:v1"),
        _label("payments", 10, 15, "latency:payments"),
    ]
    incidents = [
        # Coincide con L1 y su hipotesis acierta la causa (top-1).
        _incident("checkout", 0, (_hypothesis(("deployment:checkout:v1", "e1")),)),
        # Coincide con L2 pero su hipotesis NO acierta la causa etiquetada.
        _incident("payments", 11, (_hypothesis(("e2",), rule="error_spike"),)),
        # Incidente sin etiqueta: falso positivo.
        _incident("catalog", 60),
    ]
    known = {"deployment:checkout:v1", "e1", "e2"}

    metrics = evaluate(incidents, labels, known, simulated_hours=2.0)

    assert metrics.detected == 3
    assert metrics.precision == 2 / 3  # 2 de 3 incidentes coinciden
    assert metrics.recall == 1.0  # las 2 etiquetas fueron detectadas
    assert metrics.false_positives_per_hour == 0.5  # 1 falso positivo en 2 horas
    assert metrics.detection_latency_median_s == 30.0  # latencias 0 s y 60 s
    assert metrics.cause_top1 == 0.5  # solo L1 acerto la causa
    assert metrics.evidence_support == 1.0  # toda evidencia existe en el dataset


def test_evidence_support_detects_unknown_evidence() -> None:
    incidents = [_incident("checkout", 0, (_hypothesis(("fantasma",)),))]
    metrics = evaluate(incidents, [], known_evidence=set(), simulated_hours=1.0)
    assert metrics.evidence_support == 0.0  # la evidencia no existe en el dataset


def test_aggregate_reports_mean_and_stdev() -> None:
    a = EvaluationMetrics(3, 3, 1.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0)
    b = EvaluationMetrics(3, 3, 0.5, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    summary = aggregate([a, b])
    assert summary["precision"][0] == 0.75  # media
    assert summary["precision"][1] > 0  # hay desviacion
    assert summary["recall"] == (1.0, 0.0)  # iguales -> sin desviacion
