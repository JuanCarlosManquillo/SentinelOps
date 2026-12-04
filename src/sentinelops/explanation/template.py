"""Explicador determinista: arma el texto a partir de lo ya diagnosticado (RF-18).

Funcion pura, sin modelo ni E/S. Es el camino por defecto y el respaldo cuando el LLM
esta apagado o no responde: solo reformula hipotesis y evidencias existentes, nunca inventa.
"""

from __future__ import annotations

from dataclasses import dataclass

from sentinelops.domain.models import Explanation, Incident


def render_incident(incident: Incident) -> str:
    services = ", ".join(sorted(incident.services)) or "servicios desconocidos"
    header = f"Incidente en {services} (estado: {incident.status.value})"
    if incident.anomalies:
        header += f", desde las {incident.started_at:%H:%M} UTC"
    lines = [header + "."]
    if incident.hypotheses:
        lines.append("Causas probables, de mayor a menor confianza:")
        for hypothesis in incident.hypotheses:
            pct = round(hypothesis.confidence.value * 100)
            recommendation = hypothesis.recommendation or "sin recomendacion"
            lines.append(f"- {pct}% {hypothesis.cause}. Recomendacion: {recommendation}.")
    else:
        lines.append("Aun no hay hipotesis con evidencias suficientes.")
    return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class TemplateExplainer:
    """Explicador por plantilla; siempre disponible, sin dependencias externas."""

    async def explain(self, incident: Incident) -> Explanation:
        return Explanation(text=render_incident(incident), source="rules")
