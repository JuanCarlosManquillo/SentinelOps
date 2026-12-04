"""Composición de dependencias: el único lugar que conoce las implementaciones concretas."""

from __future__ import annotations

from datetime import timedelta

from sentinelops.application.analyze import Pipeline
from sentinelops.config import Settings
from sentinelops.detection.statistical import EwmaDetector, RobustZScoreDetector
from sentinelops.detection.threshold import ThresholdDetector
from sentinelops.diagnosis.rules import (
    DependencyDownRule,
    ErrorSpikeRule,
    RecentDeploymentRule,
    SaturationRule,
)
from sentinelops.domain.models import ServiceDependencies
from sentinelops.domain.ports import Explainer
from sentinelops.explanation.llm import LlmExplainer, OllamaClient
from sentinelops.explanation.template import TemplateExplainer


def build_pipeline(settings: Settings) -> Pipeline:
    return Pipeline(
        detectors=[
            ThresholdDetector(
                error_rate_threshold=settings.error_rate_threshold,
                latency_p95_threshold_ms=settings.latency_p95_threshold_ms,
                min_events=settings.min_events_per_window,
            ),
            RobustZScoreDetector(
                z_threshold=settings.robust_z_threshold,
                min_events=settings.min_events_per_window,
            ),
            EwmaDetector(
                alpha=settings.ewma_alpha,
                factor=settings.ewma_factor,
                min_events=settings.min_events_per_window,
            ),
        ],
        rules=[
            RecentDeploymentRule(lookback=timedelta(seconds=settings.deployment_lookback_seconds)),
            ErrorSpikeRule(),
            DependencyDownRule(),
            SaturationRule(),
        ],
        correlation_gap=timedelta(seconds=settings.correlation_gap_seconds),
        dependencies=ServiceDependencies.from_map(settings.service_dependencies),
    )


def build_explainer(settings: Settings) -> Explainer:
    """Arma el explicador: determinista por defecto; con LLM solo si esta encendido (RF-18)."""
    template = TemplateExplainer()
    if not settings.llm_enabled:
        return template
    client = OllamaClient(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        timeout=settings.llm_timeout_seconds,
    )
    return LlmExplainer(client=client, fallback=template)
