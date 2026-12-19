# Model card — heart disease risk classifier v1.0.0
**Task**: binary classification (heart disease present) from 20 tabular features. **Model**: logistic regression (C=10) with one-hot/standard scaling inside a scikit-learn Pipeline; threshold 0.44 (max F1 on out-of-fold predictions); no post-hoc calibration adopted (none/sigmoid/isotonic compared).
**Data**: `backend/data/heart_disease_large.csv`; provenance unverified, appears synthetic (see `data_audit.json`). Not known to represent real patients, so results do not transfer to clinical populations.
**Evaluation**: stratified split, test set used once; metrics and bootstrap CI in `backend/ml/artifacts/v1.0.0/metrics.json`. Comparison of 8 algorithm families in `model_comparison.csv`; the existing model was retained.
**Intended use**: education and demonstration of an ML product. **Not** for diagnosis, triage or treatment decisions.
**Explainability**: SHAP values (grouped by original feature) describe how the model arrives at a score, not what causes disease; no lifestyle-effect claims are made.
**Limitations**: unverified data, no external validation, no subgroup/fairness analysis on real data, possible drift in use (PSI monitoring is provided).
