import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from xgboost import XGBClassifier

ALGORITHMS = ("prior", "logistic", "forest", "xgboost")
SEED = 42


def estimator(algorithm, y):
    if algorithm == "prior":
        return DummyClassifier(strategy="prior")
    if algorithm == "logistic":
        features = ColumnTransformer(
            [("amount", FunctionTransformer(np.log1p), ["amount"])], remainder="passthrough"
        )
        return make_pipeline(
            features,
            StandardScaler(),
            LogisticRegression(class_weight="balanced", random_state=SEED, max_iter=500),
        )
    if algorithm == "forest":
        return RandomForestClassifier(
            n_estimators=96,
            max_samples=0.35,
            max_depth=16,
            class_weight="balanced_subsample",
            random_state=SEED,
            n_jobs=1,
        )
    if algorithm == "xgboost":
        return XGBClassifier(
            n_estimators=120,
            learning_rate=0.08,
            max_depth=4,
            tree_method="hist",
            scale_pos_weight=float(np.sqrt((len(y) - y.sum()) / y.sum())),
            subsample=0.85,
            eval_metric="aucpr",
            random_state=SEED,
            n_jobs=1,
        )
    raise ValueError("Unknown estimator")
