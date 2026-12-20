import json
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from card_fraud.contracts import FEATURES, HEADER, VIEW, WINDOWS, digest, fingerprint, revision


def dataset_id(csv: str) -> str:
    return fingerprint(Path(csv).stem, revision("data"), VIEW)


def normalize(raw: pd.DataFrame, checksum: str, quarantine: Path) -> pd.DataFrame:
    if list(raw.columns) != HEADER or raw.empty:
        raise ValueError("Invalid source schema")
    frame = raw.apply(pd.to_numeric, errors="coerce")
    frame.columns = [name.lower() for name in frame.columns]
    frame = frame.rename(columns={"time": "elapsed_seconds", "class": "is_fraud"})
    time = frame.elapsed_seconds
    valid = (
        np.isfinite(frame).all(axis=1)
        & time.between(0, 172799)
        & time.mod(1).eq(0)
        & frame.amount.between(0, 1e12)
        & frame.amount.round(2).eq(frame.amount)
        & frame.is_fraud.isin([0, 1])
        & ~time.diff().lt(0)
    )
    if not valid.all():
        quarantine.parent.mkdir(parents=True, exist_ok=True)
        quarantine.write_text(
            json.dumps(
                {
                    "source": checksum,
                    "code": "INVALID_ROW",
                    "records": (np.where(~valid)[0] + 1).tolist(),
                }
            )
        )
        raise ValueError(f"Quarantined {(~valid).sum()} invalid records")
    frame["elapsed_seconds"] = time.astype("int32")
    frame["is_fraud"] = frame.is_fraud.astype("int8")
    frame["transaction_id"] = [f"{checksum}:{i}" for i in range(1, len(frame) + 1)]
    return frame


def silver(csv: str) -> str:
    path = Path(csv)
    if digest(path) != path.stem:
        raise ValueError("Source changed")
    root = path.parents[1]
    frame = normalize(
        pd.read_csv(path, float_precision="round_trip"),
        path.stem,
        root / "quarantine" / f"{uuid4().hex}.json",
    )
    directory = root / "silver" / dataset_id(csv) / uuid4().hex
    directory.mkdir(parents=True)
    target = directory / "transactions.parquet"
    table = pa.Table.from_pandas(frame, preserve_index=False)
    column = table.schema.get_field_index("amount")
    table = table.set_column(column, "amount", table["amount"].cast(pa.decimal128(18, 2)))
    pq.write_table(table, target, compression="zstd")
    return str(target)


def window(times):
    return np.select([times < 86400, times < 129600], WINDOWS[:2], default=WINDOWS[2])


def gold(csv: str, typed: str, run_id: str) -> dict:
    source, silver_path = Path(csv), Path(typed)
    dataset = dataset_id(csv)
    folder = source.parents[1] / "gold" / dataset / silver_path.parent.name
    folder.mkdir(parents=True, exist_ok=True)
    frame = pd.read_parquet(typed)
    frame["hour"] = frame.elapsed_seconds // 3600
    hourly = frame.groupby("hour", as_index=False).agg(
        transactions=("transaction_id", "size"),
        amount=("amount", "sum"),
        frauds=("is_fraud", "sum"),
    )
    hourly.to_parquet(folder / "hourly.parquet", index=False)
    frame["amount"] = frame.amount.astype(float)
    frame["window"] = window(frame.elapsed_seconds)
    if (
        frame.transaction_id.duplicated().any()
        or hourly.transactions.sum() != len(frame)
        or hourly.frauds.sum() != frame.is_fraud.sum()
    ):
        raise ValueError("Layer reconciliation failed")
    splits = {}
    for name in WINDOWS:
        subset = frame[frame.window == name].set_index("transaction_id")
        if subset.is_fraud.nunique() != 2:
            raise ValueError(f"Missing class in {name}")
        subset[FEATURES].astype(float).to_parquet(folder / f"{name}.parquet", compression="zstd")
        subset[["is_fraud"]].to_parquet(folder / f"{name}_labels.parquet")
        splits[name] = {"rows": len(subset), "frauds": int(subset.is_fraud.sum())}
    signatures = pd.util.hash_pandas_object(frame[FEATURES], index=False)
    repeated = frame.groupby(signatures).window.nunique().gt(1).sum()
    return {
        "dataset": dataset,
        "view": VIEW,
        "features": FEATURES,
        "source_sha256": source.stem,
        "flow_run_id": run_id,
        "folder": str(folder),
        "splits": splits,
        "cross_window_vectors": int(repeated),
        "files": {str(p): digest(p) for p in [source, silver_path, *folder.glob("*.parquet")]},
    }


def content_digests(manifest):
    return {Path(path).name: sha for path, sha in manifest["files"].items()}


def intact(manifest):
    return all(Path(p).is_file() and digest(Path(p)) == sha for p, sha in manifest["files"].items())


def discard_unpublished(typed: str):
    """Delete only files from this staging attempt, never another writer's snapshot."""
    path = Path(typed)
    gold_dir = path.parents[3] / "gold" / path.parent.parent.name / path.parent.name
    for item in [path, *gold_dir.glob("*.parquet")]:
        item.unlink(missing_ok=True)
    for folder in [path.parent, gold_dir]:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
