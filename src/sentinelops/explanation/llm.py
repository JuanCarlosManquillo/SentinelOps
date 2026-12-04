"""Explicador opcional con un LLM local (RF-18).

Apagado por defecto. NUNCA crea hipotesis ni evidencias: solo redacta en prosa lo que
las reglas ya produjeron (ADR 0004). Si el modelo falla o no esta, cae al explicador
determinista, asi la API siempre responde algo util.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from sentinelops.domain.models import Explanation, Incident
from sentinelops.domain.ports import Explainer
from sentinelops.explanation.template import render_incident


class ChatClient(Protocol):
    """Cliente minimo de chat/completado; se inyecta (real o falso en pruebas)."""

    async def complete(self, prompt: str) -> str: ...


def build_prompt(incident: Incident) -> str:
    # El prompt solo contiene hechos ya diagnosticados; se le prohibe inventar.
    facts = render_incident(incident)
    return (
        "Eres un asistente que resume incidentes para un operador de guardia.\n"
        "Usa UNICAMENTE la informacion de abajo. No inventes causas ni evidencias.\n"
        "Responde con un parrafo claro y breve en espanol.\n\n"
        f"{facts}"
    )


@dataclass(frozen=True, slots=True)
class LlmExplainer:
    """Redacta con el LLM; ante cualquier fallo usa el explicador de respaldo."""

    client: ChatClient
    fallback: Explainer

    async def explain(self, incident: Incident) -> Explanation:
        try:
            text = await self.client.complete(build_prompt(incident))
        except Exception:
            # Degradacion segura: si el modelo no responde, devolvemos el texto determinista.
            return await self.fallback.explain(incident)
        return Explanation(text=text.strip(), source="llm")


@dataclass(frozen=True, slots=True)
class OllamaClient:
    """Cliente HTTP para un Ollama local. Solo se usa si el LLM esta encendido."""

    base_url: str
    model: str
    timeout: int = 30

    async def complete(self, prompt: str) -> str:
        import httpx  # import perezoso: la dependencia solo hace falta con el LLM encendido

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/api/generate",
                json={"model": self.model, "prompt": prompt, "stream": False},
            )
            response.raise_for_status()
            data = response.json()
        return str(data.get("response", ""))
