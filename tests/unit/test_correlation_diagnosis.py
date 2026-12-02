from __future__ import annotations

from datetime import timedelta

from sentinelops.correlation.correlator import correlate
from sentinelops.diagnosis.rules import (
    DependencyDownRule,
    ErrorSpikeRule,
    RecentDeploymentRule,
    SaturationRule,
    diagnose,
)
from sentinelops.domain.models import (
    Anomaly,
    Deployment,
    IncidentStatus,
    ServiceDependencies,
    TimeWindow,
)
from sentinelops.domain.ports import DiagnosisContext
from tests.factories import T0, make_anomaly, make_event


class TestCorrelation:
    def test_close_anomalies_same_service_join(self) -> None:
        incidents = correlate([make_anomaly(minute=0), make_anomaly(minute=3)], [])
        assert len(incidents) == 1
        assert len(incidents[0].anomalies) == 2

    def test_distant_anomalies_split(self) -> None:
        incidents = correlate([make_anomaly(minute=0), make_anomaly(minute=30)], [])
        assert len(incidents) == 2

    def test_different_services_split(self) -> None:
        anomalies = [make_anomaly("checkout"), make_anomaly("catalog")]
        assert len(correlate(anomalies, [])) == 2

    def test_resolved_incident_is_not_reopened_by_correlation(self) -> None:
        [first] = correlate([make_anomaly(minute=0)], [])
        resolved = first.transition_to(IncidentStatus.RESOLVED)
        incidents = correlate([make_anomaly(minute=2)], [resolved])
        assert len(incidents) == 2


class TestDependencyCorrelation:
    DEPS = ServiceDependencies.from_map({"checkout": ["payments"]})

    def test_related_services_join(self) -> None:
        # payments cae y arrastra a checkout (que depende de el): un solo incidente.
        anomalies = [make_anomaly("checkout", minute=0), make_anomaly("payments", minute=2)]
        [incident] = correlate(anomalies, [], dependencies=self.DEPS)
        assert incident.services == frozenset({"checkout", "payments"})

    def test_unrelated_services_still_split(self) -> None:
        # catalog no esta en el mapa: no se relaciona con checkout -> dos incidentes.
        anomalies = [make_anomaly("checkout", minute=0), make_anomaly("catalog", minute=2)]
        assert len(correlate(anomalies, [], dependencies=self.DEPS)) == 2

    def test_related_but_distant_in_time_split(self) -> None:
        # Relacionados pero lejos en el tiempo: siguen siendo incidentes distintos.
        anomalies = [make_anomaly("checkout", minute=0), make_anomaly("payments", minute=30)]
        assert len(correlate(anomalies, [], dependencies=self.DEPS)) == 2


class TestDiagnosis:
    def test_recent_deployment_rule(self) -> None:
        [incident] = correlate([make_anomaly(minute=0)], [])
        deploy = Deployment("checkout", "v2", T0 - timedelta(minutes=3))
        hypothesis = RecentDeploymentRule().evaluate(incident, DiagnosisContext([deploy]))
        assert hypothesis is not None
        assert "v2" in hypothesis.cause
        assert hypothesis.evidence[0] == "deployment:checkout:v2"
        assert 0.5 <= hypothesis.confidence.value <= 0.9

    def test_old_deployment_is_ignored(self) -> None:
        [incident] = correlate([make_anomaly(minute=0)], [])
        deploy = Deployment("checkout", "v2", T0 - timedelta(hours=2))
        assert RecentDeploymentRule().evaluate(incident, DiagnosisContext([deploy])) is None

    def test_error_spike_rule_uses_dominant_status(self) -> None:
        events = [make_event(i, status=503) for i in range(8)] + [make_event(8, status=500)]
        anomaly = make_anomaly(evidence=tuple(e.event_id for e in events))
        [incident] = correlate([anomaly], [])
        ctx = DiagnosisContext(events_by_id={e.event_id: e for e in events})
        hypothesis = ErrorSpikeRule().evaluate(incident, ctx)
        assert hypothesis is not None
        assert "503" in hypothesis.cause
        assert len(hypothesis.evidence) == 8

    def test_every_hypothesis_points_to_existing_evidence(self) -> None:
        events = [make_event(i, status=503) for i in range(5)]
        anomaly = make_anomaly(evidence=tuple(e.event_id for e in events))
        [incident] = correlate([anomaly], [])
        ctx = DiagnosisContext(
            deployments=[Deployment("checkout", "v9", T0 - timedelta(minutes=1))],
            events_by_id={e.event_id: e for e in events},
        )
        diagnosed = diagnose(incident, ctx, [RecentDeploymentRule(), ErrorSpikeRule()])
        known = set(ctx.events_by_id) | {"deployment:checkout:v9"}
        for hypothesis in diagnosed.hypotheses:
            assert set(hypothesis.evidence) <= known


class TestDependencyDownRule:
    DEPS = ServiceDependencies.from_map({"checkout": ["payments"]})

    def test_blames_the_failing_dependency(self) -> None:
        # Incidente que abarca checkout y su dependencia payments -> culpa a payments.
        anomalies = [make_anomaly("checkout", minute=0), make_anomaly("payments", minute=1)]
        [incident] = correlate(anomalies, [], dependencies=self.DEPS)
        ctx = DiagnosisContext(dependencies=self.DEPS)
        hypothesis = DependencyDownRule().evaluate(incident, ctx)
        assert hypothesis is not None
        assert "payments" in hypothesis.cause
        assert hypothesis.evidence

    def test_without_map_returns_none(self) -> None:
        [incident] = correlate([make_anomaly("checkout")], [])
        assert DependencyDownRule().evaluate(incident, DiagnosisContext()) is None


class TestSaturationRule:
    def _latency_anomaly(self) -> Anomaly:
        return Anomaly(
            service="checkout",
            detector="ewma",
            signal="latency_ewma",
            window=TimeWindow.starting_at(T0, 60),
            score=3.0,
            observed=1800.0,
            expected=120.0,
            evidence_ids=("lat-1",),
        )

    def test_errors_and_latency_together_flag_saturation(self) -> None:
        # Mismo servicio con error_rate Y latencia alta a la vez -> saturacion.
        [incident] = correlate([make_anomaly("checkout", minute=0), self._latency_anomaly()], [])
        hypothesis = SaturationRule().evaluate(incident, DiagnosisContext())
        assert hypothesis is not None
        assert "checkout" in hypothesis.cause

    def test_only_errors_is_not_saturation(self) -> None:
        [incident] = correlate([make_anomaly("checkout")], [])
        assert SaturationRule().evaluate(incident, DiagnosisContext()) is None
