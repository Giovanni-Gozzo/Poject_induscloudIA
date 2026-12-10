"""Tests des calculs de dérive et de performance du modèle (ADR-0011)."""
import numpy as np
import pandas as pd

from monitoring.drift import (
    categorical_psi,
    compute_feature_drift,
    evaluate_predictions,
    label_coverage,
    population_stability_index,
)
from monitoring.report import build_report


def test_psi_distribution_identique_est_proche_de_zero():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]

    assert population_stability_index(values, values) < 1e-9


def test_psi_detecte_un_decalage_numerique():
    reference = np.linspace(0, 100, 1000)
    current = np.linspace(60, 160, 1000)

    assert population_stability_index(reference, current) > 0.2


def test_psi_categoriel_detecte_un_changement_de_proportion():
    reference = ["normal"] * 80 + ["pluie"] * 20
    current = ["normal"] * 20 + ["pluie"] * 80

    assert categorical_psi(reference, current) > 0.2


def test_evaluation_parfaite():
    metrics = evaluate_predictions(
        [0, 1, 0, 1],
        [0, 1, 0, 1],
        [0.1, 0.9, 0.2, 0.8],
    )

    assert metrics["accuracy"] == 1.0
    assert metrics["precision"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["roc_auc"] == 1.0
    assert metrics["brier"] < 0.05


def test_evaluation_ignore_les_labels_manquants():
    metrics = evaluate_predictions(
        [0, None, 1, 0],
        [0, 1, 1, 0],
        [0.1, 0.2, 0.8, 0.3],
    )

    assert metrics["count"] == 3
    assert metrics["accuracy"] == 1.0


def test_couverture_des_labels():
    assert label_coverage([1, None, 0, None]) == 0.5
    assert label_coverage([]) == 0.0


def test_compute_feature_drift_et_rapport():
    reference = pd.DataFrame({
        "distance_km": np.linspace(0, 50, 100),
        "weather": ["normal"] * 80 + ["pluie"] * 20,
        "express_eligible": [1] * 50 + [0] * 50,
    })
    current = pd.DataFrame({
        "distance_km": np.linspace(20, 70, 100),
        "weather": ["normal"] * 20 + ["pluie"] * 80,
        "express_eligible": [1] * 50 + [0] * 50,
        "predicted_decision": [1] * 50 + [0] * 50,
        "predicted_probability": [0.9] * 50 + [0.1] * 50,
    })

    drift = compute_feature_drift(
        reference, current, ["distance_km"], ["weather"], threshold=0.2
    )
    assert drift["max_psi"] is not None
    assert "num:distance_km" in drift["features_over_threshold"]

    report = build_report(reference, current)
    assert report["current_count"] == 100
    assert report["label_coverage"] == 1.0
    assert report["performance"]["accuracy"] == 1.0
