"""Versioned transaction feature view shared by training and serving."""

from pathlib import Path

import pandas as pd
from psycopg.types.json import Jsonb

from card_fraud.contracts import FEATURES, VIEW, WINDOWS
from card_fraud.db import connect


def lookup(space, dataset=None):
    with connect() as db:
        row = db.execute(
            """SELECT manifest FROM datasets WHERE namespace=%s
             AND (%s::text IS NULL OR dataset=%s) ORDER BY created_at DESC LIMIT 1""",
            (space, dataset, dataset),
        ).fetchone()
    return row["manifest"] if row else None


def offline(manifest, window):
    if window not in WINDOWS or manifest["view"] != VIEW:
        raise ValueError("Invalid feature view or split")
    folder = Path(manifest["folder"])
    features = pd.read_parquet(folder / f"{window}.parquet")
    labels = pd.read_parquet(folder / f"{window}_labels.parquet").is_fraud
    if (
        list(features.columns) != FEATURES
        or not features.index.is_unique
        or not features.index.equals(labels.index)
    ):
        raise ValueError("Feature and label contract mismatch")
    return features, labels


def online(dataset, transaction_id):
    with connect() as db:
        row = db.execute(
            "SELECT features FROM online_features WHERE dataset=%s AND transaction_id=%s",
            (dataset, transaction_id),
        ).fetchone()
    return dict(zip(FEATURES, row["features"], strict=True)) if row else None


def publish(db, space, manifest):
    """Atomically expose the offline pointer, aggregates and online test vectors."""
    key = manifest["dataset"]
    values, _ = offline(manifest, "test")
    hours = pd.read_parquet(Path(manifest["folder"]) / "hourly.parquet")
    with db.transaction():
        db.execute(
            """INSERT INTO datasets(dataset,namespace,manifest) VALUES(%s,%s,%s)
            ON CONFLICT(dataset) DO UPDATE SET manifest=excluded.manifest""",
            (key, space, Jsonb(manifest)),
        )
        db.execute("DELETE FROM online_features WHERE dataset=%s", (key,))
        db.execute("DELETE FROM hourly WHERE dataset=%s", (key,))
        with db.cursor().copy("COPY online_features FROM STDIN") as copy:
            for tx, *vector in values.itertuples(name=None):
                copy.write_row((key, tx, vector))
        with db.cursor().copy("COPY hourly FROM STDIN") as copy:
            for row in hours.itertuples(index=False, name=None):
                copy.write_row((key, *row))
