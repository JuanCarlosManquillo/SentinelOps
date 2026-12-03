"""La evaluacion extremo a extremo sobre el sintetico da cifras razonables (RF-14)."""

from __future__ import annotations

from sentinelops.evaluation.runner import evaluate_seed


def test_evaluate_seed_detects_all_labels_with_backed_evidence() -> None:
    metrics = evaluate_seed(seed=42)

    assert metrics.labels == 3  # el escenario fija tres incidentes etiquetados
    assert metrics.recall == 1.0  # se detectan los tres
    assert 0.0 < metrics.precision <= 1.0
    # El despliegue defectuoso si se diagnostica por su causa: al menos 1 de 3 en top-1.
    assert metrics.cause_top1 >= 1 / 3
    # RNF-15: toda hipotesis se apoya en evidencias que existen en el dataset.
    assert metrics.evidence_support == 1.0
