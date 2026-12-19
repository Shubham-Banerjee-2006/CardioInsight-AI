import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml import config as C
from ml.bundle import PostHocCalibrator
from ml.features import FeatureEngineer, build_preprocessor, display_group
from ml.metrics import best_f1_threshold, evaluate
from ml.train import DatasetValidationError, load_and_validate


def test_schema_consistency():
    assert len(C.ALL_FEATURES) == 20 and len(set(C.ALL_FEATURES)) == 20
    assert set(C.FEATURE_METADATA) == set(C.ALL_FEATURES)
    df = pd.read_csv(C.DATA_PATH, nrows=2000)
    for f in C.NUMERIC_FEATURES:
        assert df[f].between(C.FEATURE_METADATA[f]["min"], C.FEATURE_METADATA[f]["max"]).all()


def test_dataset_validation_errors(tmp_path):
    with pytest.raises(DatasetValidationError):
        load_and_validate(tmp_path / "missing.csv")
    df = pd.read_csv(C.DATA_PATH).head(100)
    df.to_csv(tmp_path / "small.csv", index=False)
    with pytest.raises(DatasetValidationError, match="at least"):
        load_and_validate(tmp_path / "small.csv")
    big = pd.read_csv(C.DATA_PATH)
    big.drop(columns=["age"]).to_csv(tmp_path / "nocol.csv", index=False)
    with pytest.raises(DatasetValidationError, match="Missing columns"):
        load_and_validate(tmp_path / "nocol.csv")
    bad = big.copy()
    bad.loc[0, "sex"] = 7
    bad.to_csv(tmp_path / "badcode.csv", index=False)
    with pytest.raises(DatasetValidationError, match="Unexpected codes"):
        load_and_validate(tmp_path / "badcode.csv")


def test_active_model_artifacts_are_consistent():
    from app.services.ml_service import get_model_service
    svc = get_model_service()
    assert svc.available
    assert svc.metadata["feature_order"] == C.ALL_FEATURES
    assert svc.bundle.pipeline.named_steps["model"].classes_.tolist() == [0, 1]
    m = svc.metrics
    assert set(m["test"]) >= {"roc_auc", "pr_auc", "accuracy", "precision", "recall", "specificity", "f1", "brier", "log_loss"}
    assert m["protocol"]["test_set_use"].startswith("evaluated once")


def test_saved_model_reproduces_recorded_test_metrics():
    """Recompute the held-out metrics with the shipped model on the same split."""
    from sklearn.model_selection import train_test_split
    from app.services.ml_service import get_model_service
    svc = get_model_service()
    if svc.metadata.get("quick_run"):
        pytest.skip("quick artifacts use a different data subsample")
    df = pd.read_csv(C.DATA_PATH).drop_duplicates()
    _, X_test, _, y_test = train_test_split(df[C.ALL_FEATURES], df[C.TARGET_COLUMN], test_size=C.TEST_SIZE,
                                            random_state=C.RANDOM_STATE, stratify=df[C.TARGET_COLUMN])
    got = evaluate(y_test, svc.bundle.predict_proba(X_test), svc.bundle.threshold)
    assert abs(got["roc_auc"] - svc.metrics["test"]["roc_auc"]) < 1e-9
    assert got["confusion_matrix"] == svc.metrics["test"]["confusion_matrix"]


def test_no_leakage_preprocessor_fitted_on_train_only():
    df = pd.read_csv(C.DATA_PATH).sample(4000, random_state=0)
    train, test = df.iloc[:3000], df.iloc[3000:]
    pre = build_preprocessor().fit(train[C.ALL_FEATURES])
    scaler = pre.named_transformers_["numeric"]
    assert np.allclose(scaler.mean_, train[C.NUMERIC_FEATURES].mean().values)
    assert not np.allclose(scaler.mean_, df[C.NUMERIC_FEATURES].mean().values)


def test_feature_engineer_is_stateless_and_display_groups():
    X = pd.read_csv(C.DATA_PATH, nrows=5)[C.ALL_FEATURES]
    out = FeatureEngineer().fit(X).transform(X)
    assert {"hr_reserve_pct", "risk_factor_count"} <= set(out.columns) and len(out) == 5
    assert display_group("nominal__chest_pain_type_2") == "chest_pain_type" and display_group("numeric__age") == "age"


def test_calibrator_and_threshold_helpers():
    rng = np.random.RandomState(0)
    p = rng.uniform(0, 1, 3000)
    y = (rng.uniform(0, 1, 3000) < p ** 2).astype(int)  # miscalibrated
    for method in ("sigmoid", "isotonic"):
        cal = PostHocCalibrator(method).fit(p, y).transform(p)
        assert ((cal - y) ** 2).mean() < ((p - y) ** 2).mean()
    assert 0.2 <= best_f1_threshold(y, p) <= 0.8


def test_quick_training_pipeline_end_to_end(tmp_path):
    from ml.train import run
    out = run(tmp_path, quick=True)
    for name in ("model.joblib", "metadata.json", "metrics.json", "shap_global.json", "drift_reference.json", "data_audit.json"):
        assert (out / name).exists(), name
    reg = json.load(open(tmp_path / "registry.json"))
    assert reg["active_version"] in {v["version"] for v in reg["versions"]}
    m = json.load(open(out / "metrics.json"))
    assert m["decision"] in {"baseline_retained", "challenger_adopted"} and 0.9 < m["test"]["roc_auc"] < 1
