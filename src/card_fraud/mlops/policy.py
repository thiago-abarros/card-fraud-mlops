from dataclasses import dataclass

import numpy as np
from sklearn.metrics import average_precision_score


@dataclass(frozen=True)
class Candidate:
    algorithm: str
    run_id: str
    uri: str
    metrics: dict
    version: int | None = None


def evaluate(labels, scores):
    k = len(labels) * 5 // 1000
    if (
        not k
        or set(labels) != {0, 1}
        or not np.isfinite(scores).all()
        or len(scores) != len(labels)
    ):
        raise ValueError("Invalid evaluation window")
    order = np.lexsort((labels.index.to_numpy(dtype=str), -np.asarray(scores)))[:k]
    hits = int(labels.iloc[order].sum())
    metrics = {
        "ap": float(average_precision_score(labels, scores)),
        "k": k,
        "hits": hits,
        "precision_at_k": hits / k,
        "recall_at_k": hits / int(labels.sum()),
        "missed": int(labels.sum()) - hits,
        "false_alerts": k - hits,
    }
    return metrics, order


def select(candidates):
    baseline, *models = candidates
    if baseline.algorithm != "prior" or len(models) != 3:
        raise ValueError("Incomplete comparison")
    # Input order breaks exact ties in favor of the simpler estimator.
    return max(models, key=lambda c: (c.metrics["ap"], c.metrics["recall_at_k"]))


def decide(metrics, baseline, incumbent=None):
    if metrics["ap"] <= baseline["ap"] or metrics["recall_at_k"] < 0.60:
        return "REJECTED_THRESHOLD"
    if incumbent:
        changes = [metrics[k] - incumbent[k] for k in ("ap", "recall_at_k")]
        if min(changes) < 0 or max(changes) <= 0:
            return "REJECTED_REGRESSION"
    return "APPROVED"
