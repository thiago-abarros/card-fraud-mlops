"""Promotion is serialized by namespace and recoverable across service boundaries."""

import mlflow
import pandas as pd
import requests
from mlflow import MlflowClient
from psycopg.types.json import Jsonb

from card_fraud.contracts import VIEW, registry_name
from card_fraud.db import exclusive
from card_fraud.feature_store import offline
from card_fraud.mlops.policy import decide, evaluate, select
from card_fraud.mlops.tracking import champion, load, register


def incumbent_decision(current, manifest, best, baseline):
    previous = None
    if current:
        if current.tags.get("view") != VIEW:
            return "REJECTED_CONTRACT"
        x, y = offline(manifest, "validation")
        incumbent = load(f"models:/{current.name}/{current.version}", current.tags["algorithm"])
        previous, _ = evaluate(y, incumbent.predict_proba(x)[:, 1])
    return decide(best.metrics, baseline.metrics, previous)


def holdout(manifest, model):
    x, y = offline(manifest, "test")
    scores = model.predict_proba(x)[:, 1]
    metrics, indices = evaluate(y, scores)
    rows = [(i, x.index[j], float(scores[j]), bool(y.iloc[j])) for i, j in enumerate(indices, 1)]
    signatures = pd.util.hash_pandas_object(x, index=False)
    unseen = signatures.notna()
    for window in ["train", "validation"]:
        history, _ = offline(manifest, window)
        unseen &= ~signatures.isin(pd.util.hash_pandas_object(history, index=False))
    metrics["unseen_rows"] = int(unseen.sum())
    if unseen.sum() >= 200 and y[unseen].nunique() == 2:
        sensitivity, _ = evaluate(y[unseen], scores[unseen])
        metrics["unseen_ap"] = sensitivity["ap"]
        metrics["unseen_recall_at_k"] = sensitivity["recall_at_k"]
    return rows, metrics


def verify_api(space, version, first):
    _, transaction, expected, _ = first
    response = requests.get(
        f"http://api:8000/preflight/{version}/{transaction}", params={"space": space}, timeout=60
    )
    response.raise_for_status()
    result = response.json()
    if result["version"] != version or abs(result["score"] - expected) > 1e-6:
        raise ValueError("Serving parity check failed")


def restore(client, name, previous):
    if previous:
        client.set_registered_model_alias(name, "champion", previous)
    elif champion(client, name):
        client.delete_registered_model_alias(name, "champion")


def recover(db, client, name, space):
    pending = db.execute(
        """SELECT r.* FROM releases r JOIN datasets d USING(dataset)
        WHERE d.namespace=%s AND r.state='PENDING'""",
        (space,),
    ).fetchall()
    for release in pending:
        restore(client, name, release["previous"])
        db.execute("DELETE FROM releases WHERE experiment=%s", (release["experiment"],))


def promote(space, manifest, experiment, candidates):
    name = registry_name(space)
    client = MlflowClient()
    dataset = manifest["dataset"]
    best = select(candidates)
    with exclusive(name) as db:
        recover(db, client, name, space)
        prior = db.execute(
            "SELECT state, run_id FROM releases WHERE experiment=%s", (experiment,)
        ).fetchone()
        if prior:
            # A previous attempt may have committed in PostgreSQL before the tag was written.
            client.set_tag(prior["run_id"], "decision", prior["state"])
            return {"decision": "SKIPPED_UNCHANGED", "previous": prior["state"]}
        versions = {c.algorithm: register(db, client, name, dataset, c) for c in candidates[1:]}
        version = versions[best.algorithm]
        current = champion(client, name)
        previous = int(current.version) if current else None
        decision = incumbent_decision(current, manifest, best, candidates[0])
        approved = decision == "APPROVED"
        db.execute(
            """INSERT INTO releases(experiment,dataset,run_id,previous,state)
            VALUES(%s,%s,%s,%s,%s)""",
            (experiment, dataset, best.run_id, previous, "PENDING" if approved else decision),
        )
        result = {
            "decision": decision,
            "version": version,
            "algorithm": best.algorithm,
            "run_id": best.run_id,
        }
        if not approved:
            client.set_tag(best.run_id, "decision", decision)
            return result
        try:
            model = load(f"models:/{name}/{version}", best.algorithm)
            rows, metrics = holdout(manifest, model)
            verify_api(space, version, rows[0])
            client.set_registered_model_alias(name, "champion", version)
            mlflow.log_metrics({"test_" + k: v for k, v in metrics.items()}, run_id=best.run_id)
            with db.transaction():
                with db.cursor().copy("COPY review_queue FROM STDIN") as copy:
                    for row in rows:
                        copy.write_row((experiment, *row))
                db.execute(
                    "UPDATE releases SET state='APPROVED',metrics=%s,updated_at=now() WHERE experiment=%s",
                    (Jsonb(metrics), experiment),
                )
        except Exception:
            recover(db, client, name, space)
            raise
        # Tag failures after commit must never roll back a confirmed champion.
        client.set_tag(best.run_id, "decision", decision)
        return {**result, "test": metrics}
