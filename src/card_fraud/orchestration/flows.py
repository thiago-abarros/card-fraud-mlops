import json
from typing import Literal

from prefect import flow, get_run_logger, task
from prefect.runtime import flow_run, task_run
from prefect.task_runners import ThreadPoolTaskRunner

from card_fraud import feature_store
from card_fraud.contracts import Namespace, Source, fingerprint, namespace, revision
from card_fraud.data import layers
from card_fraud.data import source as adapter
from card_fraud.db import audit, exclusive
from card_fraud.mlops import release, tracking
from card_fraud.mlops.models import ALGORITHMS

Fault = Literal["none", "transient", "persistent"]


def failure(flow, run, state):
    from prefect.logging.loggers import flow_run_logger

    flow_run_logger(run, flow).error("ALERT failed flow=%s id=%s", flow.name, run.id)


def finish(space, stage, status, **details):
    audit(str(flow_run.id), space, stage, status, **details)
    get_run_logger().info(
        json.dumps({"stage": stage, "status": status, "flow_run_id": str(flow_run.id), **details})
    )


def transient(task, task_run, state):
    return isinstance(state.result(raise_on_failure=False), adapter.TemporaryFailure)


@task(name="bronze", retries=3, retry_delay_seconds=[2, 4, 8], retry_condition_fn=transient)
def ingest(source, refresh, fault):
    if fault != "none":
        if source != "demo":
            raise ValueError("Fault simulation requires demo data")
        if fault == "persistent" or task_run.run_count == 1:
            raise adapter.TemporaryFailure("Simulated HTTP 503")
    return adapter.ingest(source, refresh)


clean = task(layers.silver, name="silver")
prepare = task(layers.gold, name="gold")
fit = task(tracking.train, name="train", task_run_name="train-{algorithm}")
promote = task(release.promote, name="register-compare-publish")


@task(name="publish-feature-view")
def materialize(space, manifest):
    with exclusive(manifest["dataset"]) as db:
        feature_store.publish(db, space, manifest)


@flow(name="medallion", on_failure=[failure])
def data_flow(source: Source = "kaggle", refresh: bool = False, fault: Fault = "none"):
    space = namespace(source)
    try:
        csv = ingest(source, refresh, fault)
        dataset = layers.dataset_id(csv)
        with exclusive("prepare:" + dataset):
            existing = feature_store.lookup(space, dataset)
            if not refresh and existing and layers.intact(existing):
                finish(space, "data", "SKIPPED_UNCHANGED", dataset=dataset)
            else:
                typed = clean(csv)
                try:
                    manifest = prepare(csv, typed, str(flow_run.id))
                except Exception:
                    layers.discard_unpublished(typed)
                    raise
                if existing and layers.intact(existing):
                    if layers.content_digests(existing) != layers.content_digests(manifest):
                        layers.discard_unpublished(typed)
                        raise ValueError("Nondeterministic replay")
                    layers.discard_unpublished(typed)
                    manifest = existing
                materialize(space, manifest)
                finish(space, "data", "PUBLISHED", dataset=dataset, splits=manifest["splits"])
        return dataset
    except Exception:
        finish(space, "data", "FAILED")
        raise


@flow(name="model-lifecycle", on_failure=[failure], task_runner=ThreadPoolTaskRunner(max_workers=2))
def model_flow(space: Namespace = "real", dataset: str | None = None, challenge: bool = False):
    try:
        if challenge and space != "demo":
            raise ValueError("The tie scenario is restricted to demo")
        manifest = feature_store.lookup(space, dataset)
        if not manifest or not layers.intact(manifest):
            raise ValueError("Publish a complete dataset before training")
        key = fingerprint(
            manifest["dataset"], revision("mlops"), "tie" if challenge else "standard"
        )
        jobs = [fit.submit(space, manifest, key, a, str(flow_run.id)) for a in ALGORITHMS]
        candidates = [job.result() for job in jobs]
        result = promote(space, manifest, key, candidates)
        finish(
            space,
            "mlops",
            result["decision"],
            experiment=key,
            dataset=manifest["dataset"],
            result=result,
        )
        return result
    except Exception:
        finish(space, "mlops", "FAILED")
        raise


@flow(name="card-fraud", on_failure=[failure])
def pipeline(source: Source = "kaggle", refresh: bool = False):
    dataset = data_flow(source, refresh)
    return model_flow(namespace(source), dataset)
