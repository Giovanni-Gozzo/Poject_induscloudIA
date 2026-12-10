"""Calculs de dérive et d'évaluation du modèle (ADR-0011)."""
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

EPSILON = 1e-6


def _psi(expected_counts: np.ndarray, actual_counts: np.ndarray) -> float | None:
    """Population Stability Index à partir de deux histogrammes."""
    expected = np.asarray(expected_counts, dtype=float)
    actual = np.asarray(actual_counts, dtype=float)
    if expected.sum() == 0 or actual.sum() == 0:
        return None
    expected = np.clip(expected / expected.sum(), EPSILON, None)
    actual = np.clip(actual / actual.sum(), EPSILON, None)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def population_stability_index(
    expected: pd.Series | list,
    actual: pd.Series | list,
    buckets: int = 10,
) -> float | None:
    """PSI d'une variable numérique entre une référence et la période courante.

    Les bornes sont calculées sur la référence (quantiles), puis les valeurs
    hors bornes sont rattachées au premier ou au dernier seau. Un PSI proche de
    0 indique une distribution stable ; au-delà de 0,2, la dérive est notable.
    """
    expected_series = pd.to_numeric(pd.Series(expected), errors="coerce").dropna()
    actual_series = pd.to_numeric(pd.Series(actual), errors="coerce").dropna()
    if expected_series.empty or actual_series.empty:
        return None

    if expected_series.nunique() <= 1:
        value = expected_series.iloc[0]
        expected_counts = np.array([len(expected_series), 0])
        actual_counts = np.array([
            int((actual_series == value).sum()),
            int((actual_series != value).sum()),
        ])
        return _psi(expected_counts, actual_counts)

    quantiles = np.linspace(0.0, 1.0, buckets + 1)
    edges = np.unique(np.quantile(expected_series.to_numpy(), quantiles))
    if len(edges) < 2:
        return None
    internal_edges = edges[1:-1]
    expected_bins = np.clip(np.digitize(expected_series, internal_edges), 0, len(internal_edges))
    actual_bins = np.clip(np.digitize(actual_series, internal_edges), 0, len(internal_edges))
    n_bins = len(internal_edges) + 1
    return _psi(
        np.bincount(expected_bins, minlength=n_bins),
        np.bincount(actual_bins, minlength=n_bins),
    )


def categorical_psi(expected: pd.Series | list, actual: pd.Series | list) -> float | None:
    """PSI d'une variable catégorielle (modalités observées dans les deux jeux)."""
    expected_series = pd.Series(expected).astype(str)
    actual_series = pd.Series(actual).astype(str)
    if expected_series.empty or actual_series.empty:
        return None
    categories = sorted(set(expected_series) | set(actual_series))
    expected_counts = np.array([int((expected_series == category).sum()) for category in categories])
    actual_counts = np.array([int((actual_series == category).sum()) for category in categories])
    return _psi(expected_counts, actual_counts)


def compute_feature_drift(
    reference: pd.DataFrame,
    current: pd.DataFrame,
    numeric_features: list[str],
    categorical_features: list[str],
    threshold: float = 0.2,
) -> dict:
    """Calcule le PSI de chaque feature et le maximum observé."""
    numeric = {
        feature: population_stability_index(reference[feature], current[feature])
        for feature in numeric_features
        if feature in reference.columns and feature in current.columns
    }
    categorical = {
        feature: categorical_psi(reference[feature], current[feature])
        for feature in categorical_features
        if feature in reference.columns and feature in current.columns
    }
    values = {
        **{f"num:{name}": value for name, value in numeric.items()},
        **{f"cat:{name}": value for name, value in categorical.items()},
    }
    available = {name: value for name, value in values.items() if value is not None}
    max_psi = max(available.values()) if available else None
    over_threshold = sorted(
        name for name, value in available.items() if value >= threshold
    )
    return {
        "numeric": numeric,
        "categorical": categorical,
        "max_psi": float(max_psi) if max_psi is not None else None,
        "features_over_threshold": over_threshold,
        "threshold": threshold,
    }


def evaluate_predictions(
    y_true: pd.Series | list,
    y_pred: pd.Series | list,
    y_proba: pd.Series | list | None = None,
) -> dict:
    """Calcule les métriques supervisées quand la vérité terrain est disponible."""
    frame = pd.DataFrame({
        "y_true": pd.Series(y_true),
        "y_pred": pd.Series(y_pred),
    })
    if y_proba is not None:
        frame["y_proba"] = pd.Series(y_proba)
    frame = frame.dropna(subset=["y_true", "y_pred"])
    if frame.empty:
        return {"count": 0}

    true = frame["y_true"].astype(int)
    predicted = frame["y_pred"].astype(int)
    metrics = {
        "count": int(len(true)),
        "accuracy": float(accuracy_score(true, predicted)),
        "precision": float(precision_score(true, predicted, zero_division=0)),
        "recall": float(recall_score(true, predicted, zero_division=0)),
        "f1": float(f1_score(true, predicted, zero_division=0)),
    }
    if true.nunique() == 2:
        metrics["roc_auc"] = float(roc_auc_score(true, predicted))
    if "y_proba" in frame:
        probabilities = frame["y_proba"].astype(float)
        metrics["brier"] = float(brier_score_loss(true, probabilities))
    return metrics


def label_coverage(labels: pd.Series | list) -> float:
    """Part de prédictions pour lesquelles la vérité terrain est connue."""
    series = pd.Series(labels)
    if series.empty:
        return 0.0
    return float(series.notna().mean())
