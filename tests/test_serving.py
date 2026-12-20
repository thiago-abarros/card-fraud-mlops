from unittest.mock import MagicMock

import numpy as np
from fastapi.testclient import TestClient

from card_fraud.contracts import FEATURES
from card_fraud.mlops import release
from card_fraud.serving import api

client = TestClient(api.app)
vector = dict.fromkeys(FEATURES, 0.0)


def test_model_not_ready(monkeypatch):
    monkeypatch.setattr(api, "MlflowClient", MagicMock)
    monkeypatch.setattr(api, "champion", lambda *args: None)
    monkeypatch.setattr(api, "pending_release", lambda *args: None)
    assert client.get("/health").status_code == 200
    assert client.post("/predict", json=vector).status_code == 503


def test_no_target_or_invalid_amount():
    for item in [{}, {**vector, "class": 0}, {**vector, "amount": -1}, {**vector, "amount": "10"}]:
        assert client.post("/predict", json=item).status_code == 422


def test_score_parity_by_id(monkeypatch):
    model = MagicMock()
    model.predict_proba.return_value = np.array([[0.2, 0.8]])
    monkeypatch.setattr(api, "active", lambda space: (model, {"version": 2, "dataset": "example"}))
    monkeypatch.setattr(api, "online", lambda ds, key: vector if key == "known" else None)
    assert client.get("/transactions/missing").status_code == 404
    result = client.get("/transactions/known").json()
    assert result == client.post("/predict", json=vector).json()
    assert result["score"] == 0.8


def test_reconcile_incomplete_release():
    db, registry = MagicMock(), MagicMock()
    db.execute.return_value.fetchall.return_value = [{"experiment": "batch", "previous": 2}]
    release.recover(db, registry, "model", "demo")
    registry.set_registered_model_alias.assert_called_once_with("model", "champion", 2)
    assert "DELETE FROM releases" in db.execute.call_args.args[0]


def test_in_flight_version_is_not_public(monkeypatch):
    registry = MagicMock()
    old = registry.get_model_version.return_value
    old.version = "2"
    old.tags = {"algorithm": "forest", "view": api.VIEW, "dataset": "stable"}
    monkeypatch.setattr(api, "MlflowClient", lambda: registry)
    monkeypatch.setattr(api, "pending_release", lambda space: {"previous": 2})
    monkeypatch.setattr(api, "champion", MagicMock())
    monkeypatch.setattr(api, "cached", MagicMock())
    assert client.get("/ready").json()["version"] == 2
