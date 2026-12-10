"""Tests du formateur de logs JSON (ADR-0010)."""
import json
import logging
import sys

from app.logging_config import JsonFormatter


def _record(message: str = "Commande prédite") -> logging.LogRecord:
    record = logging.LogRecord(
        name="app.main",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )
    record.event = "order_predicted"
    record.order_id = "CMD-TEST"
    record.decision = "oui"
    record.probability = 0.93
    record.model_version = "1.2.0"
    record.api_key = "sk_do_not_log_me"
    return record


def test_json_formatter_produit_une_ligne_json():
    payload = json.loads(JsonFormatter("svc-test", "1.2.0").format(_record()))

    assert payload["level"] == "INFO"
    assert payload["service"] == "svc-test"
    assert payload["version"] == "1.2.0"
    assert payload["message"] == "Commande prédite"
    assert payload["event"] == "order_predicted"
    assert payload["order_id"] == "CMD-TEST"
    assert payload["decision"] == "oui"
    assert payload["probability"] == 0.93


def test_json_formatter_ne_loggue_pas_les_champs_non_autorises():
    payload = json.loads(JsonFormatter().format(_record()))

    assert "api_key" not in payload
    assert "sk_do_not_log_me" not in json.dumps(payload)


def test_json_formatter_gere_une_exception_sans_traceback():
    try:
        raise ValueError("erreur de test")
    except ValueError:
        record = logging.LogRecord(
            name="app.main", level=logging.ERROR, pathname=__file__, lineno=1,
            msg="échec", args=(), exc_info=sys.exc_info(),
        )
    payload = json.loads(JsonFormatter().format(record))

    assert payload["error"]["type"] == "ValueError"
    assert payload["error"]["message"] == "erreur de test"
