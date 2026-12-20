"""Exercise real COPY and rollback inside an additional rollback-only transaction."""

import os

import pandas as pd
import pytest
from psycopg.errors import UniqueViolation

from card_fraud import feature_store
from card_fraud.db import exclusive


@pytest.mark.skipif(os.getenv("CHECK_ROLLBACK") != "1", reason="Requires the demo database")
def test_failed_copy_keeps_published_snapshot(monkeypatch):
    manifest = feature_store.lookup("demo")
    assert manifest, "Run make demo before the integration suite"
    key = manifest["dataset"]
    original = pd.read_parquet

    def duplicate_hours(path):
        frame = original(path)
        return pd.concat([frame, frame]) if path.name == "hourly.parquet" else frame

    with exclusive(key) as db, db.transaction(force_rollback=True):

        def snapshot():
            return (
                db.execute("SELECT manifest FROM datasets WHERE dataset=%s", (key,)).fetchone(),
                db.execute(
                    "SELECT * FROM hourly WHERE dataset=%s ORDER BY hour", (key,)
                ).fetchall(),
                db.execute(
                    "SELECT * FROM online_features WHERE dataset=%s ORDER BY transaction_id", (key,)
                ).fetchall(),
            )

        before = snapshot()
        assert len(before[2]) == manifest["splits"]["test"]["rows"]
        monkeypatch.setattr(pd, "read_parquet", duplicate_hours)
        with pytest.raises(UniqueViolation):
            feature_store.publish(db, "demo", {**manifest, "flow_run_id": "rollback-test"})
        assert snapshot() == before
