"""Configuration des logs applicatifs (ADR-0010).

Par défaut, chaque ligne est un objet JSON sur stdout, directement exploitable
par Docker/Coolify puis par un collecteur (Grafana Alloy/Loki). Le format texte
reste disponible avec ``LOG_FORMAT=text`` pour le développement local.

Aucun secret et aucune donnée personnelle ne doivent être passés dans ``extra`` :
le formateur n'accepte qu'une liste blanche de champs.
"""
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any

from app.config import APP_VERSION, SERVICE_NAME
from app.telemetry import current_trace_ids

LOG_FORMAT_JSON = "json"
LOG_FORMAT_TEXT = "text"

# Champs métier autorisés dans les logs JSON (jamais de corps de requête ni de secret)
EXTRA_FIELDS = (
    "event",
    "request_id",
    "method",
    "route",
    "status",
    "duration_ms",
    "order_id",
    "decision",
    "probability",
    "model_version",
)


class JsonFormatter(logging.Formatter):
    """Formate un enregistrement de log en une ligne JSON."""

    def __init__(self, service_name: str = SERVICE_NAME, version: str = APP_VERSION) -> None:
        super().__init__()
        self._service_name = service_name
        self._version = version

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "service": self._service_name,
            "version": self._version,
            "environment": os.getenv("ENVIRONMENT", "dev"),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value

        trace_id, span_id = current_trace_ids()
        if trace_id:
            payload["trace_id"] = trace_id
            payload["span_id"] = span_id

        if record.exc_info:
            exception_type, exception_value, _ = record.exc_info
            payload["error"] = {
                "type": exception_type.__name__,
                "message": str(exception_value),
            }
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(
    service_name: str = SERVICE_NAME,
    version: str = APP_VERSION,
    level: str | None = None,
    log_format: str | None = None,
) -> None:
    """Configure le logger racine (idempotent, remplace les handlers existants)."""
    level_name = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    format_name = (log_format or os.getenv("LOG_FORMAT", LOG_FORMAT_JSON)).lower()

    handler = logging.StreamHandler(sys.stdout)
    if format_name == LOG_FORMAT_TEXT:
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s : %(message)s"
        ))
    else:
        handler.setFormatter(JsonFormatter(service_name=service_name, version=version))

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level_name, logging.INFO))
