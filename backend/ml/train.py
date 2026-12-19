"""Reproducible training / evaluation / model-selection pipeline.

    python -m ml.train            # full run (~20-40 min on 2 CPU cores)
    python -m ml.train --quick    # tiny smoke run (used by CI; writes to a temp dir)

Method (every number written is computed here, none is hand-entered):
  1. Validate + audit the dataset (missing, duplicates, ranges, class balance, leakage screen).
  2. ONE stratified 80/20 split (seed 42 = the original project's split). The test set is not
     used for any decision.
  3. Eight algorithm families, plus feature-engineering and L1 feature-selection variants.
     Preprocessing lives inside the Pipeline, so it is refit on each training fold (no leakage).
     Hyper-parameters: randomised search, stratified CV on TRAIN only.
  4. All finalists are scored with the same 5 stratified folds -> paired comparison against the
     existing production model (Logistic Regression C=10). A challenger replaces it only if it is
     better by more than 2 standard errors of the paired fold differences.
  5. Probability calibration (none / sigmoid / isotonic) chosen on out-of-fold TRAIN predictions.
  6. Decision threshold = max-F1 on out-of-fold TRAIN predictions.
  7. Final fit on train, ONE evaluation on the untouched test set (+ bootstrap CI).
  8. Artifacts: versioned model bundle, metrics, curves, SHAP data, drift reference, registry.
"""
import argparse
import json
import platform
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_selection import SelectFromModel
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import RandomizedSearchCV, StratifiedKFold, cross_val_predict, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline

from ml import config as C
from ml.bundle import ModelBundle, PostHocCalibrator
from ml.explain import Explainer
from ml.features import FeatureEngineer, build_preprocessor
from ml.metrics import best_f1_threshold, class_balance, curves, evaluate
from ml.models import SubsampledSVC

warnings.filterwarnings("ignore")
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)  # noqa: E731


# ----------------------------------------------------------------------------- data
class DatasetValidationError(Exception):
    pass


def load_and_validate(path: Path, min_records=C.MIN_RECORDS_REQUIRED) -> pd.DataFrame:
    if not Path(path).exists():
        raise DatasetValidationError(f"Dataset not found: {path}")
    df = pd.read_csv(path)
    if len(df) < min_records:
        raise DatasetValidationError(f"Only {len(df):,} rows; at least {min_records:,} required.")
    missing = [c for c in C.ALL_FEATURES + [C.TARGET_COLUMN] if c not in df.columns]
    if missing:
        raise DatasetValidationError(f"Missing columns: {missing}")
    if not set(df[C.TARGET_COLUMN].dropna().unique()).issubset({0, 1}):
        raise DatasetValidationError("Target must be binary 0/1.")
    for f in C.BINARY_FEATURES + C.NOMINAL_FEATURES:
        bad = set(df[f].dropna().unique()) - set(C.FEATURE_METADATA[f]["values"])
        if bad:
            raise DatasetValidationError(f"Unexpected codes in {f}: {sorted(bad)}")
    return df


def audit(df, X_train, X_test) -> dict:
    y = df[C.TARGET_COLUMN]
    num = C.NUMERIC_FEATURES
    single = {c: float(max(roc_auc_score(y, df[c]), 1 - roc_auc_score(y, df[c]))) for c in C.ALL_FEATURES}
    train_keys = set(map(tuple, X_train.values.tolist()))
    return {
        "rows": int(len(df)), "columns": int(df.shape[1]),
        "missing_values": int(df.isna().sum().sum()), "duplicate_rows": int(df.duplicated().sum()),
        "class_balance": class_balance(y),
        "feature_ranges": {c: [float(df[c].min()), float(df[c].max())] for c in C.ALL_FEATURES},
        "rows_outside_schema_range": int(sum(((df[c] < C.FEATURE_METADATA[c]["min"]) |
                                              (df[c] > C.FEATURE_METADATA[c]["max"])).sum() for c in num)),
        "top_single_feature_auc": dict(sorted(single.items(), key=lambda kv: -kv[1])[:5]),
        "test_rows_identical_to_train_row": int(sum(tuple(r) in train_keys for r in X_test.values.tolist())),
        "provenance": C.DATASET_NOTE,
    }


def drift_reference(X_train: pd.DataFrame) -> dict:
    ref = {"numeric": {}, "categorical": {}}
    for f in C.NUMERIC_FEATURES:
        edges = np.unique(np.quantile(X_train[f], np.linspace(0, 1, 11)))
        edges[0], edges[-1] = -np.inf, np.inf
        counts = np.histogram(X_train[f], bins=edges)[0]
        ref["numeric"][f] = {"mean": float(X_train[f].mean()), "std": float(X_train[f].std()),
                             "edges": [None if np.isinf(e) else float(e) for e in edges],
                             "proportions": (counts / counts.sum()).tolist()}
    for f in C.BINARY_FEATURES + C.NOMINAL_FEATURES:
        vc = X_train[f].value_counts(normalize=True)
        ref["categorical"][f] = {str(int(k)): float(v) for k, v in vc.items()}
    return ref


# ----------------------------------------------------------------------------- candidates
def make_pipe(model, engineered=False, scale=True, selector=None):
    steps = []
    if engineered:
        steps.append(("engineer", FeatureEngineer()))
    steps.append(("preprocessor", build_preprocessor(engineered, scale)))
    if selector is not None:
        steps.append(("selector", selector))
    steps.append(("model", model))
    return Pipeline(steps)


def candidates(quick: bool):
    from catboost import CatBoostClassifier
    from lightgbm import LGBMClassifier
    from xgboost import XGBClassifier
    rs, nj = C.RANDOM_STATE, 2
    tr = 60 if quick else 150  # trees for forests
    out = {
        "Logistic Regression": (make_pipe(LogisticRegression(max_iter=3000, random_state=rs)),
                                {"model__C": [0.03, 0.1, 0.3, 1, 3, 10, 30]}),
        "Logistic Regression + engineered features": (
            make_pipe(LogisticRegression(max_iter=3000, random_state=rs), engineered=True),
            {"model__C": [0.1, 1, 10]}),
        "Logistic Regression + L1 feature selection": (
            make_pipe(LogisticRegression(max_iter=3000, random_state=rs),
                      selector=SelectFromModel(LogisticRegression(penalty="l1", solver="liblinear", C=0.05,
                                                                   random_state=rs), threshold=1e-6)),
            {"model__C": [1, 10]}),
        "Random Forest": (make_pipe(RandomForestClassifier(n_estimators=tr, n_jobs=nj, random_state=rs), scale=False),
                          {"model__max_depth": [8, 12, 16, None], "model__min_samples_leaf": [2, 5, 10]}),
        "Extra Trees": (make_pipe(ExtraTreesClassifier(n_estimators=tr, n_jobs=nj, random_state=rs), scale=False),
                        {"model__max_depth": [12, 16, None], "model__min_samples_leaf": [2, 5, 10]}),
        "HistGradientBoosting": (make_pipe(HistGradientBoostingClassifier(random_state=rs), scale=False),
                                 {"model__learning_rate": [0.03, 0.06, 0.1], "model__max_depth": [3, 5, None],
                                  "model__max_iter": [100, 200, 300], "model__l2_regularization": [0, 1, 10]}),
        "XGBoost": (make_pipe(XGBClassifier(n_estimators=300, tree_method="hist", n_jobs=nj, random_state=rs,
                                            eval_metric="logloss", verbosity=0), scale=False),
                    {"model__max_depth": [2, 3, 4, 6], "model__learning_rate": [0.03, 0.06, 0.1],
                     "model__subsample": [0.7, 0.9, 1.0], "model__reg_lambda": [1, 5, 10]}),
        "LightGBM": (make_pipe(LGBMClassifier(n_estimators=300, n_jobs=nj, random_state=rs, verbose=-1), scale=False),
                     {"model__num_leaves": [7, 15, 31], "model__learning_rate": [0.03, 0.06, 0.1],
                      "model__min_child_samples": [20, 50, 100], "model__reg_lambda": [0, 5, 10]}),
        "CatBoost": (make_pipe(CatBoostClassifier(iterations=300, thread_count=nj, random_seed=rs, verbose=0,
                                                  allow_writing_files=False), scale=False),
                     {"model__depth": [3, 4, 6], "model__learning_rate": [0.05, 0.1], "model__l2_leaf_reg": [1, 5, 10]}),
        "SVM (RBF, 8k-row subsample)": (make_pipe(SubsampledSVC(random_state=rs)),
                                        {"model__C": [0.3, 1, 3], "model__gamma": ["scale", 0.01]}),
    }
    if quick:
        keep = ["Logistic Regression", "Logistic Regression + engineered features", "HistGradientBoosting", "XGBoost"]
        out = {k: out[k] for k in keep}
    return out


def pos_proba(pipe, X):
    classes = [int(c) for c in pipe.named_steps["model"].classes_]
    return pipe.predict_proba(X)[:, classes.index(C.POSITIVE_CLASS)]


# ----------------------------------------------------------------------------- main
def run(out_root: Path, quick: bool = False, data_path: Path = C.DATA_PATH, min_records=C.MIN_RECORDS_REQUIRED):
    t_start = time.time()
    out_root.mkdir(parents=True, exist_ok=True)
    df = load_and_validate(data_path, min_records)
    df = df.drop_duplicates().reset_index(drop=True)
    if quick:
        df = df.sample(6000, random_state=C.RANDOM_STATE).reset_index(drop=True)
    X, y = df[C.ALL_FEATURES], df[C.TARGET_COLUMN]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=C.TEST_SIZE, random_state=C.RANDOM_STATE, stratify=y)
    data_audit = audit(df, X_train, X_test)
    log("rows", len(df), "pos rate", round(float(y.mean()), 4))

    n_splits = 3 if quick else 5
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=C.RANDOM_STATE)
    tune_cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=C.RANDOM_STATE)

    # --- existing production model spec, scored under the SAME folds ---
    baseline_spec = make_pipe(LogisticRegression(C=10, max_iter=3000, random_state=C.RANDOM_STATE))
    base_folds = cross_val_score(baseline_spec, X_train, y_train, cv=cv, scoring="roc_auc")
    log(f"baseline (LR C=10) CV AUC {base_folds.mean():.4f}")

    rows, tuned, fold_scores = [], {}, {}
    for name, (est, grid) in candidates(quick).items():
        t0 = time.time()
        n_iter = int(min(2 if quick else 5, np.prod([len(v) for v in grid.values()])))
        search = RandomizedSearchCV(est, grid, n_iter=n_iter, cv=tune_cv, scoring="roc_auc",
                                    random_state=C.RANDOM_STATE, n_jobs=1, refit=True)
        search.fit(X_train, y_train)
        folds = cross_val_score(search.best_estimator_, X_train, y_train, cv=cv, scoring="roc_auc")
        tuned[name], fold_scores[name] = search.best_estimator_, folds
        diff = folds - base_folds
        rows.append({"model": name, "cv_roc_auc_mean": float(folds.mean()), "cv_roc_auc_std": float(folds.std(ddof=1)),
                     "paired_diff_vs_baseline": float(diff.mean()),
                     "paired_diff_se": float(diff.std(ddof=1) / np.sqrt(len(diff))),
                     "best_params": json.dumps(search.best_params_, default=str), "seconds": round(time.time() - t0, 1)})
        log(f"{name}: CV AUC {folds.mean():.4f}±{folds.std(ddof=1):.4f}  {search.best_params_}  ({time.time()-t0:.0f}s)")

    comp = pd.DataFrame(rows).sort_values("cv_roc_auc_mean", ascending=False).reset_index(drop=True)
    best_name = comp.iloc[0]["model"]
    best_row = comp.iloc[0]
    # decision rule: challenger must beat the existing model by >2 SE of paired fold differences and >0.001 AUC
    beats = (best_row["paired_diff_vs_baseline"] > 2 * best_row["paired_diff_se"]
             and best_row["paired_diff_vs_baseline"] > 0.001)
    # compare against the best LR-family entry as "existing"; baseline spec is LR C=10
    if beats:
        decision, selected_name, selected = "challenger_adopted", best_name, tuned[best_name]
        version = "2.0.0"
    else:
        decision, selected_name, selected = "baseline_retained", "Logistic Regression", clone(baseline_spec)
        version = "1.0.0"
    log(f"DECISION: {decision} -> {selected_name} (v{version}); best challenger {best_name} "
        f"diff={best_row['paired_diff_vs_baseline']:+.4f} se={best_row['paired_diff_se']:.4f}")

    # --- calibration & threshold from out-of-fold TRAIN predictions ---
    oof = cross_val_predict(selected, X_train, y_train, cv=cv, method="predict_proba")[:, 1]
    cal_cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=C.RANDOM_STATE)
    cal_rows = []
    for method in ["none", "sigmoid", "isotonic"]:
        pred = np.zeros_like(oof)
        for tri, tei in cal_cv.split(oof.reshape(-1, 1), y_train):
            if method == "none":
                pred[tei] = oof[tei]
            else:
                pred[tei] = PostHocCalibrator(method).fit(oof[tri], y_train.iloc[tri]).transform(oof[tei])
        cal_rows.append({"method": method, "brier": float(brier_score_loss(y_train, pred)),
                         "log_loss": float(log_loss(y_train, np.clip(pred, 1e-15, 1 - 1e-15)))})
    none_row = cal_rows[0]
    best_cal = min(cal_rows[1:], key=lambda r: r["brier"])
    use_cal = best_cal["brier"] < none_row["brier"] - 1e-4 and best_cal["log_loss"] <= none_row["log_loss"]
    calibrator = PostHocCalibrator(best_cal["method"]).fit(oof, y_train) if use_cal else None
    cal_oof = calibrator.transform(oof) if calibrator else oof
    threshold = best_f1_threshold(y_train, cal_oof)
    log("calibration:", cal_rows, "-> adopted:", best_cal["method"] if use_cal else "none", "| threshold", threshold)

    # --- final fit; single test evaluation ---
    selected.fit(X_train, y_train)
    bundle = ModelBundle(pipeline=selected, threshold=threshold, version=version,
                         model_name=selected_name, calibrator=calibrator)
    p_test = bundle.predict_proba(X_test)
    test_metrics = evaluate(y_test, p_test, threshold)
    test_metrics_05 = evaluate(y_test, p_test, 0.5)
    rng = np.random.RandomState(C.RANDOM_STATE)
    yt = y_test.values
    boots = []
    for _ in range(300 if quick else 1000):
        i = rng.randint(0, len(yt), len(yt))
        boots.append(roc_auc_score(yt[i], p_test[i]))
    auc_ci = [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]

    # existing model on the same test rows + equivalence check
    baseline_report, equivalence = {}, {}
    old_path = C.BASELINE_DIR / "final_model.joblib"
    if old_path.exists() and not quick:
        old = joblib.load(old_path)
        p_old = old.predict_proba(X_test)[:, 1]
        old_thr = json.load(open(C.BASELINE_DIR / "final_metadata.json"))["decision_threshold"]
        baseline_report = evaluate(y_test, p_old, old_thr)
        refit = clone(baseline_spec).fit(X_train, y_train)
        equivalence = {"max_abs_prob_diff_refit_vs_existing": float(np.abs(pos_proba(refit, X_test) - p_old).max())}
    orig_path = C.BASELINE_DIR / "original_model.joblib"
    original_report = {}
    if orig_path.exists() and not quick:
        o = joblib.load(orig_path)
        original_report = evaluate(y_test, o.predict_proba(X_test)[:, 1], 0.5)
    log("TEST:", {k: round(v, 4) for k, v in test_metrics.items() if isinstance(v, float)})

    # --- artifacts ---
    vdir = out_root / f"v{version}"
    vdir.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, vdir / "model.joblib", compress=3)
    background = X_train.sample(min(200, len(X_train)), random_state=C.RANDOM_STATE)
    background.to_csv(vdir / "background.csv", index=False)

    # SHAP (global + dependence sample)
    log("computing SHAP ...")
    expl = Explainer(selected, background)
    sample = X_test.sample(min(1500 if not quick else 200, len(X_test)), random_state=C.RANDOM_STATE)
    sv, base, groups = expl.explain(sample)
    shap_global = {
        "units": "log-odds contribution to the model's raw score",
        "base_value": base,
        "importance": sorted(({"feature": g, "label": C.FEATURE_METADATA.get(g, {}).get("label", g),
                               "mean_abs_shap": float(np.abs(sv[:, i]).mean())} for i, g in enumerate(groups)),
                             key=lambda r: -r["mean_abs_shap"]),
        "samples": {g: {"values": [float(v) for v in sample[g].values[:600]],
                        "shap": [round(float(v), 4) for v in sv[:600, i]]}
                    for i, g in enumerate(groups) if g in C.ALL_FEATURES},
    }
    json.dump(shap_global, open(vdir / "shap_global.json", "w"))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import shap
        exp = shap.Explanation(values=sv, base_values=np.full(len(sv), base),
                               data=sample[[g for g in groups if g in sample.columns]].values
                               if all(g in sample.columns for g in groups) else None,
                               feature_names=[C.FEATURE_METADATA.get(g, {}).get("label", g) for g in groups])
        plt.figure(figsize=(8, 6))
        shap.plots.beeswarm(exp, max_display=20, show=False)
        plt.tight_layout()
        plt.savefig(vdir / "shap_summary.png", dpi=130)
        plt.close()
    except Exception as exc:  # plotting must never break training
        log("SHAP plot skipped:", exc)

    json.dump(drift_reference(X_train), open(vdir / "drift_reference.json", "w"), indent=1)
    json.dump(data_audit, open(vdir / "data_audit.json", "w"), indent=2)
    comp.to_csv(vdir / "model_comparison.csv", index=False)

    metadata = {
        "version": version, "model_name": selected_name, "created_at": datetime.now(timezone.utc).isoformat(),
        "decision": decision, "classes": [0, 1], "positive_class": C.POSITIVE_CLASS,
        "positive_class_meaning": "heart disease present in the training data (heart_disease = 1)",
        "decision_threshold": threshold, "calibration": best_cal["method"] if use_cal else "none",
        "feature_order": C.ALL_FEATURES, "random_state": C.RANDOM_STATE,
        "environment": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                        "numpy": np.__version__, "pandas": pd.__version__},
        "training_rows": int(len(X_train)), "test_rows": int(len(X_test)), "dataset_note": C.DATASET_NOTE,
        "quick_run": quick,
    }
    json.dump(metadata, open(vdir / "metadata.json", "w"), indent=2)
    metrics = {
        "version": version, "selected_model": selected_name, "decision": decision,
        "selection_rule": ("A challenger replaces the existing Logistic Regression only if its paired CV ROC-AUC "
                           "gain over it exceeds 2 standard errors and 0.001 (same stratified folds, train rows only)."),
        "protocol": {"split": f"stratified {int((1-C.TEST_SIZE)*100)}/{int(C.TEST_SIZE*100)}, seed {C.RANDOM_STATE}",
                     "cv": f"{n_splits}-fold stratified on training rows",
                     "threshold_selection": "max F1 on out-of-fold training predictions",
                     "test_set_use": "evaluated once after all decisions were frozen"},
        "baseline_cv_roc_auc": {"mean": float(base_folds.mean()), "std": float(base_folds.std(ddof=1))},
        "candidates": comp.to_dict(orient="records"),
        "calibration_comparison": cal_rows, "calibration_adopted": best_cal["method"] if use_cal else "none",
        "class_balance_train": class_balance(y_train),
        "test": test_metrics, "test_at_0.5": test_metrics_05, "test_roc_auc_95ci": auc_ci,
        "existing_model_test": baseline_report, "original_model_test_at_0.5": original_report,
        "baseline_equivalence": equivalence,
        "curves": curves(y_test, p_test),
        "caveat": C.DATASET_NOTE,
        "train_minutes": round((time.time() - t_start) / 60, 1),
    }
    json.dump(metrics, open(vdir / "metrics.json", "w"), indent=2)

    registry_path = out_root / "registry.json"
    reg = json.load(open(registry_path)) if registry_path.exists() else {"versions": []}
    reg["versions"] = [v for v in reg["versions"] if v["version"] != version]
    reg["versions"].append({"version": version, "model_name": selected_name, "decision": decision,
                            "created_at": metadata["created_at"], "path": f"v{version}",
                            "test_roc_auc": test_metrics["roc_auc"], "test_pr_auc": test_metrics["pr_auc"]})
    reg["active_version"] = version
    json.dump(reg, open(registry_path, "w"), indent=2)
    log(f"done in {(time.time()-t_start)/60:.1f} min -> {vdir}")
    return vdir


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    out = Path(a.out) if a.out else C.ARTIFACTS_DIR
    try:
        run(out, quick=a.quick)
    except DatasetValidationError as e:
        print("DATASET ERROR:", e)
        sys.exit(1)
