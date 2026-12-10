"""Tests de l'initialisation des traces OpenTelemetry (ADR-0009)."""
from app.telemetry import configure_tracing, current_trace_ids, get_tracer


def test_tracing_desactive_sans_collecteur(monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)

    assert configure_tracing() is False
    assert current_trace_ids() == (None, None)


def test_tracer_noop_utilisable_sans_provider():
    with get_tracer(__name__).start_as_current_span("test"):
        trace_id, span_id = current_trace_ids()

    assert trace_id is None
    assert span_id is None
