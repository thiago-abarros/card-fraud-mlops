import numpy as np
import pandas as pd
import pytest

from card_fraud.mlops.policy import Candidate, decide, evaluate, select


def test_budget():
    y = pd.Series([1, 1, 1, 0, 0] + [1] * 7 + [0] * 988)
    metrics, indices = evaluate(y, -np.arange(len(y)))
    assert metrics["k"] == 5
    assert metrics["precision_at_k"] == 0.6
    assert metrics["recall_at_k"] == 0.3
    assert list(indices) == list(range(5))


def test_tie_break():
    labels = pd.Series([1] + [0] * 199, index=[str(i) for i in reversed(range(200))])
    metrics, indices = evaluate(labels, np.ones(200))
    assert indices[0] == 199 and metrics["hits"] == 0


@pytest.mark.parametrize(
    "y,scores", [([0, 1], [0, 1]), ([1] * 200, [1] * 200), ([0, 1] * 100, [np.nan] * 200)]
)
def test_invalid_samples(y, scores):
    with pytest.raises(ValueError):
        evaluate(pd.Series(y), np.array(scores))


def test_selection_and_gate():
    metrics = {"ap": 0.80, "recall_at_k": 0.60}
    reference = {"ap": 0.01}
    candidates = [
        Candidate(name, "run", "uri", metrics)
        for name in ["prior", "logistic", "forest", "xgboost"]
    ]
    assert select(candidates).algorithm == "logistic"
    with pytest.raises(ValueError):
        select(candidates[:-1])
    assert decide(metrics, reference) == "APPROVED"
    assert decide(metrics, reference, metrics) == "REJECTED_REGRESSION"
    assert decide(metrics, reference, {**metrics, "ap": 0.77}) == "APPROVED"
    assert decide(metrics, reference, {"ap": 0.79, "recall_at_k": 0.7}) == "REJECTED_REGRESSION"
    assert decide({**metrics, "recall_at_k": 0.59}, reference) == "REJECTED_THRESHOLD"
    assert decide(metrics, metrics) == "REJECTED_THRESHOLD"
