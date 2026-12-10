"""Rapport quotidien de dérive et de performance du modèle (ADR-0011).

Usage :
    python -m monitoring.report --mongo-uri mongodb://localhost:27017
    python -m monitoring.report --output monitoring_report.json
"""
import argparse
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from monitoring.drift import compute_feature_drift, evaluate_predictions, label_coverage
from training.data import generate_orders_dataset
from training.repository import build_order_repository

logger = logging.getLogger(__name__)

NUMERIC_FEATURES = [
    "hour", "day_of_week", "weekend", "distance_km", "order_value_eur",
    "weight_kg", "stock_available", "preparation_time_min", "carrier_capacity",
]
CATEGORICAL_FEATURES = ["weather", "delivery_zone", "customer_type"]
TARGET = "express_eligible"


def build_report(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    threshold: float = 0.2,
) -> dict:
    """Construit le rapport JSON de monitoring (dérive + performance si labels)."""
    drift = compute_feature_drift(
        reference, current, NUMERIC_FEATURES, CATEGORICAL_FEATURES, threshold=threshold
    )
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "reference_count": int(len(reference)),
        "current_count": int(len(current)),
        "drift": drift,
        "label_coverage": label_coverage(current[TARGET]) if TARGET in current else 0.0,
        "performance": None,
    }

    if TARGET in current and "predicted_decision" in current:
        report["performance"] = evaluate_predictions(
            current[TARGET],
            current["predicted_decision"],
            current["predicted_probability"] if "predicted_probability" in current else None,
        )
    return report


def load_current(mongo_uri: str | None, rows: int = 1000) -> pd.DataFrame:
    """Charge les commandes depuis MongoDB, ou génère un jeu de démonstration."""
    if not mongo_uri:
        return generate_orders_dataset(n_rows=rows, random_state=7)

    repository = build_order_repository(mongo_uri=mongo_uri)
    try:
        return pd.DataFrame(repository.get_all())
    finally:
        repository.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rapport de monitoring du modèle.")
    parser.add_argument("--mongo-uri", default=os.getenv("MONGO_URI"))
    parser.add_argument("--rows", type=int, default=1000)
    parser.add_argument("--threshold", type=float, default=0.2)
    parser.add_argument("--output", type=Path, default=Path("monitoring_report.json"))
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    args = parse_args()

    reference = generate_orders_dataset()
    current = load_current(args.mongo_uri, rows=args.rows)
    if current.empty:
        logger.warning("Aucune commande courante : rapport de dérive non calculable")
        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "reference_count": int(len(reference)),
            "current_count": 0,
            "drift": None,
            "label_coverage": 0.0,
            "performance": None,
        }
    else:
        report = build_report(reference, current, threshold=args.threshold)

    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
