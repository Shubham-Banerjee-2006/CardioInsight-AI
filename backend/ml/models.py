"""Estimator helpers: candidate model factories and a subsampled SVM wrapper."""
import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.svm import SVC


class SubsampledSVC(ClassifierMixin, BaseEstimator):
    """RBF-SVM trained on at most `max_samples` stratified rows (SVMs scale ~O(n^2)).

    This is disclosed wherever the SVM is reported; it is a compute-budget compromise.
    """

    def __init__(self, C=1.0, gamma="scale", max_samples=8000, random_state=42):
        self.C, self.gamma, self.max_samples, self.random_state = C, gamma, max_samples, random_state

    def fit(self, X, y):
        y = np.asarray(y)
        rng = np.random.RandomState(self.random_state)
        if len(y) > self.max_samples:
            idx = np.concatenate([
                rng.choice(np.where(y == c)[0], int(self.max_samples * (y == c).mean()), replace=False)
                for c in np.unique(y)])
        else:
            idx = np.arange(len(y))
        self.svc_ = SVC(C=self.C, gamma=self.gamma, probability=True, random_state=self.random_state)
        self.svc_.fit(X[idx], y[idx])
        self.classes_ = self.svc_.classes_
        return self

    def predict_proba(self, X):
        return self.svc_.predict_proba(X)

    def predict(self, X):
        return self.svc_.predict(X)
