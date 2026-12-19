"""Preprocessing pipelines and optional feature engineering (leak-free: fit inside Pipeline)."""
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.config import BINARY_FEATURES, NOMINAL_FEATURES, NUMERIC_FEATURES


class FeatureEngineer(BaseEstimator, TransformerMixin):
    """Adds simple, row-wise derived features. Stateless, so it cannot leak."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        X = pd.DataFrame(X).copy()
        X["hr_reserve_pct"] = X["max_heart_rate"] / (220 - X["age"]).clip(lower=1)
        X["chol_to_activity"] = np.log1p(X["cholesterol"]) - np.log1p(X["physical_activity"])
        X["risk_factor_count"] = X[["smoking", "diabetes", "hypertension", "family_history"]].sum(axis=1)
        X["age_x_bp"] = (X["age"] / 50.0) * (X["resting_bp"] / 130.0)
        return X


ENGINEERED_NUMERIC = ["hr_reserve_pct", "chol_to_activity", "risk_factor_count", "age_x_bp"]


def build_preprocessor(engineered: bool = False, scale: bool = True) -> ColumnTransformer:
    numeric = NUMERIC_FEATURES + (ENGINEERED_NUMERIC if engineered else [])
    return ColumnTransformer(
        [("binary", "passthrough", BINARY_FEATURES),
         ("nominal", OneHotEncoder(handle_unknown="ignore"), NOMINAL_FEATURES),
         ("numeric", StandardScaler() if scale else "passthrough", numeric)],
        remainder="drop", verbose_feature_names_out=True)


def display_group(transformed_name: str) -> str:
    """Map a transformed column (e.g. 'nominal__chest_pain_type_2') back to its source feature."""
    name = transformed_name.split("__", 1)[-1]
    for f in NOMINAL_FEATURES:
        if name == f or name.startswith(f + "_"):
            return f
    return name
