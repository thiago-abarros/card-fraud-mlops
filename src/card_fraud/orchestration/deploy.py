import os
from pathlib import Path

import mlflow
from mlflow import MlflowClient
from prefect import get_client
from prefect.client.schemas.actions import WorkPoolCreate
from prefect.schedules import Cron
from prefect.types.entrypoint import EntrypointType

from card_fraud.contracts import registry_name
from card_fraud.db import connect
from card_fraud.orchestration.flows import data_flow, model_flow, pipeline

POOL = "card-fraud-batch"


def setup():
    with connect() as db:
        db.execute(Path("sql/schema.sql").read_text())
    registry = MlflowClient()
    for space in ["demo", "real"]:
        name = registry_name(space)
        mlflow.set_experiment(name)
        if not registry.search_registered_models(f"name='{name}'"):
            registry.create_registered_model(name)
    with get_client(sync_client=True) as client:
        client.create_work_pool(WorkPoolCreate(name=POOL, type="process"), overwrite=True)
    schedule = Cron(os.environ["SCHEDULE"], timezone="America/Sao_Paulo")
    for flow, name in [(data_flow, "data"), (model_flow, "mlops"), (pipeline, "daily")]:
        flow.to_deployment(
            name=name,
            work_pool_name=POOL,
            entrypoint_type=EntrypointType.MODULE_PATH,
            job_variables={"working_dir": "/app"},
            parameters={"source": os.environ["SCHEDULE_SOURCE"]} if flow == pipeline else {},
            schedules=[schedule] if flow == pipeline else [],
        ).apply()
        print(f"Deployed {flow.name}/{name}")


if __name__ == "__main__":
    setup()
