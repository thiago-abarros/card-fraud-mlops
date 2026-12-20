from functools import lru_cache

import pandas as pd
from fastapi import FastAPI, HTTPException
from mlflow import MlflowClient
from pydantic import ConfigDict, Field, create_model

from card_fraud.contracts import COMPONENTS, FEATURES, VIEW, Namespace, registry_name
from card_fraud.db import connect
from card_fraud.feature_store import online
from card_fraud.mlops.tracking import champion, load

app = FastAPI(title="Card Fraud | Review scoring", version="1.0")
Vector = create_model(
    "Transaction",
    __config__=ConfigDict(extra="forbid", allow_inf_nan=False, strict=True),
    amount=(float, Field(ge=0, le=1e12)),
    **{k: (float, ...) for k in COMPONENTS},
)


@lru_cache(maxsize=4)
def cached(name, version, algorithm):
    return load(f"models:/{name}/{version}", algorithm)


def pending_release(space):
    with connect() as db:
        return db.execute(
            """SELECT r.previous, r.dataset, t.algorithm, t.version FROM releases r
            JOIN datasets d USING(dataset) JOIN training t ON t.run_id=r.run_id
            WHERE d.namespace=%s AND r.state='PENDING'""",
            (space,),
        ).fetchone()


@app.get("/preflight/{version}/{transaction_id}", include_in_schema=False)
def preflight(version: int, transaction_id: str, space: Namespace):
    pending = pending_release(space)
    if not pending or pending["version"] != version:
        raise HTTPException(404, "No pending release")
    model = cached(registry_name(space), version, pending["algorithm"])
    vector = online(pending["dataset"], transaction_id)
    if not vector:
        raise HTTPException(404, "Unknown transaction")
    return score(model, {"version": version}, vector)


def active(space):
    name = registry_name(space)
    try:
        client = MlflowClient()
        current = champion(client, name)
        pending = pending_release(space)
        if pending:
            current = (
                client.get_model_version(name, pending["previous"]) if pending["previous"] else None
            )
        if current and current.tags["view"] == VIEW:
            version = int(current.version)
            return cached(name, version, current.tags["algorithm"]), {
                "version": version,
                "dataset": current.tags["dataset"],
                "space": space,
                "algorithm": current.tags["algorithm"],
            }
    except Exception:
        raise HTTPException(503, "Model registry unavailable") from None
    raise HTTPException(503, "No compatible champion")


def score(model, meta, values):
    x = pd.DataFrame([values], columns=FEATURES, dtype=float)
    return {**meta, "score": float(model.predict_proba(x)[0, 1])}


@app.get("/health")
def health():
    return {"status": "live"}


@app.get("/ready")
def ready(space: Namespace = "real"):
    return active(space)[1]


@app.post("/predict")
def predict(vector: Vector, space: Namespace = "real"):
    return score(*active(space), vector.model_dump())


@app.get("/transactions/{transaction_id}")
def by_id(transaction_id: str, space: Namespace = "real"):
    model, meta = active(space)
    vector = online(meta["dataset"], transaction_id)
    if vector is None:
        raise HTTPException(404, "Unknown transaction")
    return score(model, meta, vector)
