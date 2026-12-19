"""SHAP-based explanations, grouped back to the original (user-facing) features.

Values are in log-odds of the model's raw score. They describe what drove the MODEL's output;
they are not medical causation.
"""
import numpy as np
import pandas as pd
import shap
from sklearn.linear_model import LogisticRegression

from ml.config import ALL_FEATURES
from ml.features import display_group


def _dense(a):
    return a.toarray() if hasattr(a, "toarray") else np.asarray(a)


class Explainer:
    def __init__(self, pipeline, background: pd.DataFrame):
        self.pipeline = pipeline
        self.pre = pipeline[:-1]
        self.est = pipeline.named_steps["model"]
        self.names = [display_group(n) for n in self.pre.get_feature_names_out()]
        self.groups = list(dict.fromkeys(self.names))
        bg = _dense(self.pre.transform(background))
        if isinstance(self.est, LogisticRegression):
            self.kind = "linear"
            self.sh = shap.LinearExplainer(self.est, bg)
        elif type(self.est).__name__ in {"XGBClassifier", "LGBMClassifier", "CatBoostClassifier",
                                         "RandomForestClassifier", "ExtraTreesClassifier"}:
            self.kind = "tree"
            self.sh = shap.TreeExplainer(self.est)
        else:  # HistGradientBoosting, SVM: model-agnostic fallback on a small background
            self.kind = "generic"
            bgs = shap.sample(bg, 40, random_state=0)
            def f(z):  # explain in log-odds, like the linear/tree paths
                p = np.clip(self.est.predict_proba(z)[:, 1], 1e-6, 1 - 1e-6)
                return np.log(p / (1 - p))
            self.sh = shap.Explainer(f, bgs, algorithm="permutation")
            self._generic_base = float(np.mean(f(bgs)))

    def _raw_values(self, Z):
        if self.kind == "generic":
            v = self.sh(Z, max_evals=2 * Z.shape[1] + 1).values
            return v, self._generic_base
        v = self.sh.shap_values(Z)
        if isinstance(v, list):
            v = v[-1]
        v = np.asarray(v)
        if v.ndim == 3:
            v = v[..., -1]
        base = self.sh.expected_value
        base = float(np.ravel(base)[-1]) if np.ndim(base) else float(base)
        return v, base

    def explain(self, X: pd.DataFrame):
        """Return (grouped_values[n, g], base_value, group_names)."""
        Z = _dense(self.pre.transform(X[ALL_FEATURES]))
        v, base = self._raw_values(Z)
        grouped = np.zeros((v.shape[0], len(self.groups)))
        for j, name in enumerate(self.names):
            grouped[:, self.groups.index(name)] += v[:, j]
        return grouped, base, self.groups
