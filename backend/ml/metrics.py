"""Evaluation helpers shared by training, API and tests."""
import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.metrics import (accuracy_score, average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, log_loss, precision_recall_curve, precision_score, recall_score,
                             roc_auc_score, roc_curve)


def evaluate(y_true, y_proba, threshold=0.5) -> dict:
    y_true, y_proba = np.asarray(y_true), np.asarray(y_proba)
    y_pred = (y_proba >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    p = np.clip(y_proba, 1e-15, 1 - 1e-15)
    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "specificity": float(tn / (tn + fp)) if (tn + fp) else 0.0,
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, y_proba)),
        "pr_auc": float(average_precision_score(y_true, y_proba)),
        "brier": float(brier_score_loss(y_true, y_proba)),
        "log_loss": float(log_loss(y_true, p)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def curves(y_true, y_proba, points=60, bins=10) -> dict:
    """Down-sampled ROC / PR / calibration curve data for the admin dashboard."""
    fpr, tpr, _ = roc_curve(y_true, y_proba)
    prec, rec, _ = precision_recall_curve(y_true, y_proba)

    def thin(a, b):
        idx = np.unique(np.linspace(0, len(a) - 1, points).astype(int))
        return [{"x": round(float(a[i]), 4), "y": round(float(b[i]), 4)} for i in idx]

    frac_pos, mean_pred = calibration_curve(y_true, y_proba, n_bins=bins, strategy="uniform")
    counts, _ = np.histogram(y_proba, bins=np.linspace(0, 1, bins + 1))
    return {"roc": thin(fpr, tpr), "pr": thin(rec, prec),
            "calibration": [{"predicted": round(float(m), 4), "observed": round(float(f), 4)}
                            for m, f in zip(mean_pred, frac_pos)],
            "probability_histogram": [int(c) for c in counts]}


def best_f1_threshold(y_true, y_proba) -> float:
    grid = np.arange(0.20, 0.801, 0.01)
    scores = [f1_score(y_true, (y_proba >= t).astype(int)) for t in grid]
    return float(round(grid[int(np.argmax(scores))], 2))


def class_balance(y) -> dict:
    y = np.asarray(y)
    pos = int(y.sum())
    return {"positives": pos, "negatives": int(len(y) - pos), "positive_rate": float(pos / len(y)),
            "imbalance_ratio": float((len(y) - pos) / max(pos, 1))}
