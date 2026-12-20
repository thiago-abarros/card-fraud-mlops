from pathlib import Path

import mlflow
import numpy as np
import sklearn
import xgboost
from mlflow import MlflowClient
from mlflow.models import infer_signature
from psycopg.types.json import Jsonb
from sklearn.metrics import precision_recall_curve

from card_fraud.contracts import VIEW, digest, registry_name, revision
from card_fraud.db import exclusive
from card_fraud.feature_store import offline
from card_fraud.mlops.models import SEED, estimator
from card_fraud.mlops.policy import Candidate, evaluate


def load(uri, algorithm):
    flavor = mlflow.xgboost if algorithm == "xgboost" else mlflow.sklearn
    return flavor.load_model(uri)


def log_artifact(model, algorithm, sample):
    options = {
        "name": "classifier",
        "signature": infer_signature(sample, model.predict(sample)),
        "pip_requirements": [
            f"scikit-learn=={sklearn.__version__}",
            f"xgboost=={xgboost.__version__}",
            "pandas",
            "skops",
        ],
    }
    if algorithm == "xgboost":
        return mlflow.xgboost.log_model(model, **options).model_uri
    return mlflow.sklearn.log_model(
        model,
        serialization_format="skops",
        skops_trusted_types=["sklearn.tree._tree.Tree"],
        **options,
    ).model_uri


def train(space, manifest, experiment, algorithm, flow_id):
    with exclusive(experiment + algorithm) as db:
        record = db.execute(
            "SELECT * FROM training WHERE experiment=%s AND algorithm=%s", (experiment, algorithm)
        ).fetchone()
        if record:
            return Candidate(
                algorithm, record["run_id"], record["uri"], record["metrics"], record["version"]
            )
        x, y = offline(manifest, "train")
        validation, target = offline(manifest, "validation")
        model = estimator(algorithm, y)
        tags = {
            "experiment_key": experiment,
            "dataset": manifest["dataset"],
            "flow_run_id": flow_id,
            "view": VIEW,
            "algorithm": algorithm,
            "policy": "ap-recall-v1",
            "code_digest": revision("mlops"),
            "lock_digest": digest(Path("uv.lock")),
        }
        group = MlflowClient().get_experiment_by_name(registry_name(space))
        with mlflow.start_run(
            experiment_id=group.experiment_id, run_name=algorithm, tags=tags
        ) as run:
            run_id = run.info.run_id
            mlflow.log_params(
                {
                    "seed": SEED,
                    "train_end": 86400,
                    "validation_end": 129600,
                    **{k: str(v) for k, v in model.get_params().items() if "__" not in k},
                }
            )
            model.fit(x, y)
            scores = model.predict_proba(validation)[:, 1]
            metrics, _ = evaluate(target, scores)
            mlflow.log_metrics({"validation_" + k: v for k, v in metrics.items()})
            precision, recall, _ = precision_recall_curve(target, scores)
            mlflow.log_dict({"precision": precision.tolist(), "recall": recall.tolist()}, "pr.json")
            mlflow.log_dict(manifest, "manifest.json")
            uri = log_artifact(model, algorithm, x.head(2))
            check = load(uri, algorithm)
            np.testing.assert_allclose(check.predict_proba(validation)[:, 1], scores, atol=1e-6)
        db.execute(
            """INSERT INTO training(experiment,algorithm,run_id,uri,metrics)
            VALUES (%s,%s,%s,%s,%s)""",
            (experiment, algorithm, run_id, uri, Jsonb(metrics)),
        )
        return Candidate(algorithm, run_id, uri, metrics)


def register(db, client, name, dataset, candidate):
    versions = client.search_model_versions(f"name='{name}' AND run_id='{candidate.run_id}'")
    if versions:
        version = versions[0]
    else:
        version = mlflow.register_model(
            candidate.uri,
            name,
            tags={"algorithm": candidate.algorithm, "dataset": dataset, "view": VIEW},
        )
    db.execute(
        "UPDATE training SET version=%s WHERE run_id=%s", (int(version.version), candidate.run_id)
    )
    client.set_registered_model_alias(name, "challenger_" + candidate.algorithm, version.version)
    return int(version.version)


def champion(client, name):
    model = client.get_registered_model(name)
    version = model.aliases.get("champion")
    return client.get_model_version(name, version) if version else None
