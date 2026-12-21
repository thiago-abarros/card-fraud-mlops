"""Test publication against PostgreSQL and a private, disposable MLflow registry."""

import os
from contextlib import nullcontext
from unittest.mock import Mock

import pytest
from mlflow import MlflowClient
from psycopg.errors import UniqueViolation

from card_fraud import feature_store
from card_fraud.db import connect
from card_fraud.mlops import release
from card_fraud.mlops.policy import Candidate

pytestmark = pytest.mark.skipif(os.getenv("CHECK_ROLLBACK") != "1", reason="Requires demo data")
NAME = "card-fraud-demo"


@pytest.fixture
def publication(tmp_path, monkeypatch):
    manifest = feature_store.lookup("demo")
    assert manifest, "Run make demo before the integration suite"
    uri = f"sqlite:///{tmp_path}/registry.db"
    client = MlflowClient(tracking_uri=uri, registry_uri=uri)
    client.create_registered_model(NAME)
    previous = client.create_run("0").info.run_id
    candidates = [
        Candidate(
            name, client.create_run("0").info.run_id, "unused", {"ap": i / 4, "recall_at_k": 0.9}
        )
        for i, name in enumerate(("prior", "logistic", "forest", "xgboost"))
    ]
    run_id = candidates[-1].run_id
    client.create_model_version(NAME, (tmp_path / "previous").as_uri(), run_id=previous)
    client.create_model_version(NAME, (tmp_path / "candidate").as_uri(), run_id=run_id)
    client.set_registered_model_alias(NAME, "champion", "1")
    rows = [(1, "tx", 0.85, True)]
    monkeypatch.setattr(release, "MlflowClient", lambda: client)
    monkeypatch.setattr(release, "register", Mock(return_value=2))
    monkeypatch.setattr(release, "incumbent_decision", Mock(return_value="APPROVED"))
    monkeypatch.setattr(release, "load", Mock())
    monkeypatch.setattr(release, "holdout", Mock(return_value=(rows, {"hits": 1})))
    monkeypatch.setattr(release, "verify_api", Mock())
    monkeypatch.setattr(release.mlflow, "log_metrics", Mock())
    with connect() as db:
        # Keep real commit boundaries and uniqueness constraints without touching existing releases.
        db.execute("CREATE TEMP TABLE releases (LIKE public.releases INCLUDING ALL)")
        db.execute("CREATE TEMP TABLE review_queue (LIKE public.review_queue INCLUDING ALL)")
        monkeypatch.setattr(release, "exclusive", lambda _: nullcontext(db))

        def publish():
            return release.promote("demo", manifest, "batch", candidates)

        yield db, client, run_id, rows, publish


def test_queue_failure_restores_alias_without_approving_candidate(publication):
    db, client, run_id, rows, publish = publication
    rows.append((2, "tx", 0.75, False))
    with pytest.raises(UniqueViolation):
        publish()
    assert not db.execute("SELECT * FROM releases").fetchall()
    assert not db.execute("SELECT * FROM review_queue").fetchall()
    assert int(client.get_model_version_by_alias(NAME, "champion").version) == 1
    assert client.get_run(run_id).data.tags.get("decision") != "APPROVED"

    rows.pop()
    assert publish()["decision"] == "APPROVED"
    assert int(client.get_model_version_by_alias(NAME, "champion").version) == 2
    assert client.get_run(run_id).data.tags["decision"] == "APPROVED"


def test_tag_outage_after_commit_is_repaired_on_replay(publication, monkeypatch):
    db, client, run_id, _, publish = publication
    with monkeypatch.context() as patch:
        patch.setattr(client, "set_tag", Mock(side_effect=TimeoutError("registry unavailable")))
        with pytest.raises(TimeoutError):
            publish()
    assert db.execute("SELECT state FROM releases").fetchone() == {"state": "APPROVED"}
    assert int(client.get_model_version_by_alias(NAME, "champion").version) == 2
    assert publish()["decision"] == "SKIPPED_UNCHANGED"
    assert client.get_run(run_id).data.tags["decision"] == "APPROVED"
    assert db.execute("SELECT count(*) AS n FROM review_queue").fetchone()["n"] == 1
    release.holdout.assert_called_once()
