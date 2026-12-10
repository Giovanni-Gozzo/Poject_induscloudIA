"""Initialisation des traces OpenTelemetry (ADR-0009).

Les traces sont **optionnelles** : elles ne sont activées que si la variable
``OTEL_EXPORTER_OTLP_ENDPOINT`` est définie. Sans collecteur, l'application
fonctionne normalement et aucun export réseau n'est tenté.

Exemple local :

    docker run --rm -p 3000:3000 -p 4318:4318 grafana/otel-lgtm:latest
    export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
"""
import logging
import os
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

logger = logging.getLogger(__name__)

DEFAULT_SERVICE_NAME = "eligibilite-livraison-express"
DEFAULT_SAMPLE_RATIO = 0.10

_configured = False


def current_trace_ids() -> tuple[str | None, str | None]:
    """Renvoie ``(trace_id, span_id)`` du span courant, ou ``(None, None)``.

    Utilisé par le formateur de logs JSON pour corréler une ligne de log et sa
    trace (ADR-0009 et ADR-0010).
    """
    context = trace.get_current_span().get_span_context()
    if not context.is_valid:
        return None, None
    return format(context.trace_id, "032x"), format(context.span_id, "016x")


def get_tracer(name: str) -> trace.Tracer:
    """Renvoie un tracer nommé (no-op tant qu'aucun provider n'est configuré)."""
    return trace.get_tracer(name)


def _instrument_libraries() -> None:
    """Instrumente les bibliothèques utilisées par l'application.

    Chaque instrumentation est isolée : une incompatibilité de version ne doit
    pas empêcher l'API de démarrer.
    """
    instrumentations = (
        ("opentelemetry.instrumentation.pymongo", "PymongoInstrumentor"),
        ("opentelemetry.instrumentation.psycopg", "PsycopgInstrumentor"),
        ("opentelemetry.instrumentation.pika", "PikaInstrumentor"),
    )
    for module_name, class_name in instrumentations:
        try:
            module = __import__(module_name, fromlist=[class_name])
            getattr(module, class_name)().instrument()
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("Instrumentation OpenTelemetry indisponible : %s", class_name,
                           exc_info=True)


def configure_tracing(
    app: Any | None = None,
    service_name: str = DEFAULT_SERVICE_NAME,
    version: str = "dev",
) -> bool:
    """Active les traces si un collecteur OTLP est configuré.

    Retourne ``True`` si le provider a été installé, ``False`` sinon. L'appel est
    idempotent : les imports multiples de ``app.main`` (tests, workers) ne
    dupliquent pas les instrumentations.
    """
    global _configured  # pylint: disable=global-statement
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    if not endpoint or _configured:
        return False

    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # pylint: disable=import-outside-toplevel
            OTLPSpanExporter,
        )
    except ImportError:  # pragma: no cover - dépendance optionnelle
        logger.warning("Exportateur OTLP absent : traces désactivées")
        return False

    try:
        sample_ratio = float(os.getenv("OTEL_TRACES_SAMPLE_RATIO", str(DEFAULT_SAMPLE_RATIO)))
    except ValueError:
        sample_ratio = DEFAULT_SAMPLE_RATIO

    resource = Resource.create({
        "service.name": service_name,
        "service.version": version,
        "deployment.environment": os.getenv("ENVIRONMENT", "dev"),
    })
    provider = TracerProvider(
        resource=resource,
        sampler=ParentBased(TraceIdRatioBased(max(0.0, min(1.0, sample_ratio)))),
    )
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
    )
    trace.set_tracer_provider(provider)

    if app is not None:
        try:
            from opentelemetry.instrumentation.fastapi import (  # pylint: disable=import-outside-toplevel
                FastAPIInstrumentor,
            )
            FastAPIInstrumentor.instrument_app(app)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("Instrumentation FastAPI indisponible", exc_info=True)

    _instrument_libraries()
    _configured = True
    logger.info("Traces OpenTelemetry activées vers %s (échantillon %.0f %%)",
                endpoint, sample_ratio * 100,
                extra={"event": "tracing_enabled"})
    return True
