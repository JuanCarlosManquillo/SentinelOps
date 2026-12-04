"""Explicaciones de incidentes (RF-18): determinista por defecto, LLM opcional."""

from __future__ import annotations

from dataclasses import dataclass

from sentinelops.domain.models import Confidence, Hypothesis, Incident
from sentinelops.explanation.llm import LlmExplainer, build_prompt
from sentinelops.explanation.template import TemplateExplainer
from tests.factories import make_anomaly


def _incident() -> Incident:
    incident = Incident.open_from(make_anomaly("checkout", minute=0))
    hypothesis = Hypothesis(
        cause="Despliegue reciente v2",
        confidence=Confidence(0.86),
        evidence=("deployment:checkout:v2",),
        rule="recent_deployment",
        recommendation="revertir",
    )
    return incident.with_hypotheses((hypothesis,))


@dataclass
class FakeClient:
    reply: str

    async def complete(self, prompt: str) -> str:
        return self.reply


class FailingClient:
    async def complete(self, prompt: str) -> str:
        raise RuntimeError("sin modelo")


async def test_template_explainer_uses_hypotheses() -> None:
    result = await TemplateExplainer().explain(_incident())
    assert result.source == "rules"
    assert "Despliegue reciente v2" in result.text


async def test_llm_explainer_uses_client() -> None:
    explainer = LlmExplainer(client=FakeClient("Resumen breve"), fallback=TemplateExplainer())
    result = await explainer.explain(_incident())
    assert result.source == "llm"
    assert result.text == "Resumen breve"


async def test_llm_explainer_falls_back_on_error() -> None:
    # Si el modelo falla, degradamos al explicador determinista (RF-18).
    explainer = LlmExplainer(client=FailingClient(), fallback=TemplateExplainer())
    result = await explainer.explain(_incident())
    assert result.source == "rules"
    assert "Despliegue reciente v2" in result.text


def test_prompt_contains_facts_and_guardrail() -> None:
    prompt = build_prompt(_incident())
    assert "Despliegue reciente v2" in prompt  # el prompt lleva los hechos
    assert "No inventes" in prompt  # y la prohibicion de inventar
