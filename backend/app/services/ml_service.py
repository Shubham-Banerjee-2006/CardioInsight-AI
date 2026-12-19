"""Loads the active model version and turns raw predictions into explained, user-facing results."""
import json
import logging
import threading
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ml import config as C
from ml.explain import Explainer

log = logging.getLogger("ml")

DISCLAIMER = ("CardioInsight AI is an educational machine-learning project. Its output is a statistical model estimate, "
              "not a medical diagnosis, not a clinically validated risk category and not a substitute for professional "
              "medical advice.")
EMERGENCY = ("If you have chest pain, severe difficulty breathing, fainting, or other symptoms that may be serious, "
             "seek immediate medical attention (in India call 112 or your local emergency number) instead of waiting "
             "for an app result.")
EXPLANATION_NOTE = ("These values show how much each input moved the model's own calculation. They do not show causes, "
                    "and they are not medical advice or a prediction of how your health would change.")


def format_value(feature: str, value) -> str:
    meta = C.FEATURE_METADATA[feature]
    if meta["type"] == "numeric":
        v = float(value)
        txt = f"{v:.1f}" if meta.get("step", 1) != 1 else f"{int(v)}"
        unit = meta.get("unit")
        if not unit:
            return txt
        return f"{txt} (scale {unit})" if "\u2013" in unit else f"{txt} {unit}"
    return meta["values"][int(value)]


def probability_display(p: float) -> str:
    pct = p * 100
    if pct < 0.05:
        return "<0.1%"
    if pct >= 99.95:
        return ">99.9%"
    return f"{pct:.1f}%"


class ModelService:
    def __init__(self, root: Path = C.ARTIFACTS_DIR):
        self.root = Path(root)
        self.bundle = None
        self.metadata: dict = {}
        self.metrics: dict = {}
        self.shap_global: dict = {}
        self.drift_reference: dict = {}
        self.registry: dict = {}
        self.explainer: Explainer | None = None
        self.error: str | None = None
        self._lock = threading.Lock()
        self.load()

    @property
    def available(self) -> bool:
        return self.bundle is not None and self.error is None

    def load(self) -> None:
        try:
            self.registry = json.load(open(self.root / "registry.json"))
            vdir = self.root / self.registry["versions"][-1]["path"]
            for v in self.registry["versions"]:
                if v["version"] == self.registry["active_version"]:
                    vdir = self.root / v["path"]
            self.metadata = json.load(open(vdir / "metadata.json"))
            if self.metadata["feature_order"] != C.ALL_FEATURES:
                raise ValueError("model feature order does not match the application schema")
            self.bundle = joblib.load(vdir / "model.joblib")
            self.metrics = json.load(open(vdir / "metrics.json"))
            self.shap_global = json.load(open(vdir / "shap_global.json"))
            self.drift_reference = json.load(open(vdir / "drift_reference.json"))
            bg = pd.read_csv(vdir / "background.csv")
            self.explainer = Explainer(self.bundle.pipeline, bg)
            self.vdir = vdir
            self.error = None
            log.info("model loaded", extra={"event": "model_loaded"})
        except Exception:  # noqa: BLE001
            log.exception("could not load model")
            self.bundle, self.error = None, "The prediction model could not be loaded."

    def info(self) -> dict:
        m = self.metadata
        return {"available": self.available, "version": m.get("version"), "model_name": m.get("model_name"),
                "created_at": m.get("created_at"), "decision_threshold": m.get("decision_threshold"),
                "calibration": m.get("calibration"), "training_rows": m.get("training_rows"),
                "test_rows": m.get("test_rows"), "features": C.ALL_FEATURES, "dataset_note": C.DATASET_NOTE,
                "positive_class_meaning": m.get("positive_class_meaning"),
                "limitations": [
                    "Trained on a dataset of unverified provenance that appears to be synthetic.",
                    "Evaluated only on a held-out split of that same dataset; there is no external or clinical validation.",
                    "Outputs are model estimates, not diagnoses, and should not guide medical decisions.",
                    "Inputs outside the training ranges are rejected, not extrapolated."]}

    def predict(self, inputs: dict) -> dict:
        if not self.available:
            raise RuntimeError(self.error or "model unavailable")
        X = pd.DataFrame([inputs])[C.ALL_FEATURES]
        with self._lock:
            p = float(self.bundle.predict_proba(X)[0])
            grouped, base, groups = self.explainer.explain(X)
        thr = float(self.bundle.threshold)
        pred = int(p >= thr)
        contribs = []
        for g, s in zip(groups, grouped[0]):
            s = float(s)
            label = C.FEATURE_METADATA[g]["label"]
            direction = "neutral" if abs(s) < 0.05 else ("increases" if s > 0 else "decreases")
            val = format_value(g, inputs[g])
            word = {"increases": "raised", "decreases": "lowered", "neutral": "barely changed"}[direction]
            contribs.append({"feature": g, "label": label, "value_display": val, "shap": round(s, 4),
                             "direction": direction,
                             "sentence": f"{label} ({val}) {word} the model's estimate."})
        contribs.sort(key=lambda c: -abs(c["shap"]))
        return {
            "probability": round(p, 6), "probability_display": probability_display(p), "prediction": pred,
            "prediction_label": "Positive model output" if pred else "Negative model output",
            "threshold": round(thr, 4), "model_version": self.bundle.version, "model_name": self.bundle.model_name,
            "explanation": {"method": "SHAP", "units": "log-odds contribution to the model's raw score",
                            "base_value": round(float(base), 4), "contributions": contribs, "note": EXPLANATION_NOTE},
        }


_service: ModelService | None = None


def get_model_service() -> ModelService:
    global _service
    if _service is None:
        from app.core.config import get_settings
        d = get_settings().model_artifacts_dir
        _service = ModelService(Path(d)) if d else ModelService()
    return _service
