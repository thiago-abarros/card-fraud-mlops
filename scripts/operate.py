"""Run the same checks from the worker or a development container."""

import argparse
import json
import os

import requests
from prefect.deployments import run_deployment

from card_fraud.db import connect
from card_fraud.feature_store import lookup, online

API = "http://api:8000"
DEPLOYMENTS = {
    "data": "medallion/data",
    "mlops": "model-lifecycle/mlops",
    "run": "card-fraud/daily",
}


def dispatch(action, parameters, expect_failure=False):
    run = run_deployment(DEPLOYMENTS[action], parameters=parameters, timeout=1800, poll_interval=2)
    print(f"{run.state.name} {os.environ['PREFECT_URL']}/runs/flow-run/{run.id}")
    if not (run.state.is_failed() if expect_failure else run.state.is_completed()):
        raise SystemExit(f"Unexpected state: {run.state.name}")
    return str(run.id)


def check_api(space):
    params = {"space": space}
    response = requests.get(f"{API}/ready", params=params, timeout=60)
    if response.status_code == 503:
        print("No champion available. Check release decisions and the registry.")
        report(space)
    response.raise_for_status()
    meta = response.json()
    dataset = meta["dataset"]
    manifest = lookup(space, dataset)
    with connect() as db:
        row = db.execute(
            """SELECT r.*,t.algorithm,t.version FROM releases r JOIN training t USING(run_id)
            WHERE r.dataset=%s AND t.version=%s AND r.state='APPROVED'""",
            (dataset, meta["version"]),
        ).fetchone()
        if not row:
            raise ValueError("No approved release for served version")
        key = row["experiment"]
        counts = db.execute(
            """SELECT sum(transactions) AS n,sum(frauds) AS bad FROM hourly
            WHERE dataset=%s""",
            (dataset,),
        ).fetchone()
        queue = db.execute(
            "SELECT * FROM review_queue WHERE experiment=%s ORDER BY position", (key,)
        ).fetchall()
        online_count = db.execute(
            "SELECT count(*) AS n FROM online_features WHERE dataset=%s", (dataset,)
        ).fetchone()["n"]
        if counts["n"] != sum(w["rows"] for w in manifest["splits"].values()) or counts[
            "bad"
        ] != sum(w["frauds"] for w in manifest["splits"].values()):
            raise ValueError("Gold counts differ")
        if (
            len(queue) != online_count * 5 // 1000
            or online_count != manifest["splits"]["test"]["rows"]
            or sum(q["is_fraud"] for q in queue) != row["metrics"]["hits"]
        ):
            raise ValueError("Queue reconciliation failed")
    first = queue[0]
    tx = first["transaction_id"]
    for resp in [
        requests.get(f"{API}/transactions/{tx}", params=params, timeout=30),
        requests.post(f"{API}/predict", params=params, json=online(dataset, tx), timeout=30),
    ]:
        resp.raise_for_status()
        result = resp.json()
        if result["version"] != meta["version"] or abs(result["score"] - first["score"]) > 1e-6:
            raise ValueError("Offline / online mismatch")
    print(
        json.dumps(
            {
                **meta,
                "run_id": row["run_id"],
                "test": row["metrics"],
                "transaction_id": tx,
                "score": first["score"],
            },
            indent=2,
        )
    )


def report(space):
    with connect() as db:
        for row in db.execute(
            """SELECT stage,status,flow_run_id,recorded_at FROM audit WHERE namespace=%s
            ORDER BY recorded_at DESC LIMIT 6""",
            (space,),
        ):
            print(*row.values())
        latest = db.execute(
            """SELECT details->>'experiment' AS id FROM audit WHERE namespace=%s AND stage='mlops'
            AND status!='FAILED' ORDER BY recorded_at DESC LIMIT 1""",
            (space,),
        ).fetchone()
        if latest:
            for row in db.execute(
                """SELECT algorithm,version,metrics FROM training WHERE experiment=%s
                ORDER BY (metrics->>'ap')::float DESC""",
                (latest["id"],),
            ):
                print(row["algorithm"], row["version"], row["metrics"])
    view = lookup(space)
    if view:
        print(
            json.dumps(
                {k: view[k] for k in ("view", "dataset", "splits", "cross_window_vectors")},
                indent=2,
            )
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=[*DEPLOYMENTS, "status", "verify", "report", "failures", "challenge"]
    )
    parser.add_argument("--source", choices=["kaggle", "demo", "local"], default="kaggle")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    space = "demo" if args.source == "demo" else "real"
    if args.action == "status":
        for url, path in [
            ("PREFECT_URL", "http://prefect:4200/api/health"),
            ("MLFLOW_URL", "http://mlflow:5000/health"),
            ("SERVING_URL", API + "/health"),
        ]:
            resp = requests.get(path, timeout=5)
            resp.raise_for_status()
            print(url, os.environ[url], resp.status_code)
        report(space)
    elif args.action == "report":
        report(space)
    elif args.action == "verify":
        check_api(space)
    elif args.action == "failures":
        dispatch("data", {"source": "demo", "fault": "transient"})
        dispatch("data", {"source": "demo", "fault": "persistent"}, expect_failure=True)
        report("demo")
    elif args.action == "challenge":
        check_api("demo")
        run = dispatch("mlops", {"space": "demo", "challenge": True})
        with connect() as db:
            decision = db.execute(
                "SELECT status FROM audit WHERE flow_run_id=%s", (run,)
            ).fetchone()
            if decision["status"] not in ("REJECTED_REGRESSION", "SKIPPED_UNCHANGED"):
                raise ValueError("Expected a tie rejection")
        check_api("demo")
        report("demo")
    else:
        params = (
            {"space": space}
            if args.action == "mlops"
            else {"source": args.source, "refresh": args.refresh}
        )
        dispatch(args.action, params)
        report(space)


if __name__ == "__main__":
    main()
