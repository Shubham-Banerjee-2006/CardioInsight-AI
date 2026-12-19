"""Deployable model bundle: fitted pipeline + optional post-hoc calibrator + threshold."""
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from ml.config import ALL_FEATURES, POSITIVE_CLASS


class PostHocCalibrator:
    """Maps raw probabilities to calibrated ones. Fitted on out-of-fold TRAIN predictions only."""

    def __init__(self, method: str):
        assert method in ("sigmoid", "isotonic")
        self.method = method

    @staticmethod
    def _logit(p):
        p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def fit(self, p, y):
        if self.method == "sigmoid":
            self.model_ = LogisticRegression(C=1e6, max_iter=1000).fit(self._logit(p), y)
        else:
            self.model_ = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(np.asarray(p), y)
        return self

    def transform(self, p):
        if self.method == "sigmoid":
            return self.model_.predict_proba(self._logit(p))[:, 1]
        return self.model_.predict(np.asarray(p))


@dataclass
class ModelBundle:
    pipeline: Any
    threshold: float
    version: str
    model_name: str
    calibrator: Optional[PostHocCalibrator] = None
    feature_order: list = field(default_factory=lambda: list(ALL_FEATURES))

    def _pos_index(self):
        classes = [int(c) for c in self.pipeline.named_steps["model"].classes_]
        return classes.index(POSITIVE_CLASS)

    def raw_proba(self, X: pd.DataFrame) -> np.ndarray:
        return self.pipeline.predict_proba(X[self.feature_order])[:, self._pos_index()]

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        p = self.raw_proba(X)
        return self.calibrator.transform(p) if self.calibrator is not None else p
