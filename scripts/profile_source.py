"""Verify the pinned CSV and print aggregate counts without exporting any rows."""

import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path
from zipfile import ZipFile

CSV_NAME = "creditcard.csv"
SIZE = 150_828_752
SHA256 = "76274b691b16a6c49d3f159c883398e03ccd6d1ee12d9d8ee38f4b4b98551a89"
HEADER = ["Time", *(f"V{i}" for i in range(1, 29)), "Amount", "Class"]


def split_for(seconds: int) -> str:
    if seconds < 86_400:
        return "train"
    if seconds < 129_600:
        return "validation"
    return "test"


def profile(path: Path) -> dict:
    splits = {key: {"rows": 0, "frauds": 0} for key in ("train", "validation", "test")}
    distinct = set()
    previous = -1
    with ZipFile(path) as archive:
        if archive.getinfo(CSV_NAME).file_size != SIZE:
            raise ValueError("Unexpected CSV size. Check dataset version 3.")
        with archive.open(CSV_NAME) as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
                raise ValueError("Unexpected CSV digest. Review the source before proceeding.")
        with archive.open(CSV_NAME) as source:
            reader = csv.reader(io.TextIOWrapper(source, encoding="utf-8", newline=""))
            if next(reader) != HEADER:
                raise ValueError("Unexpected CSV schema")
            for index, row in enumerate(reader, 1):
                if len(row) != len(HEADER) or row[-1] not in {"0", "1"}:
                    raise ValueError(f"Invalid record {index}")
                values = list(map(float, row))
                seconds, amount = values[0], values[-2]
                if not all(map(math.isfinite, values)) or amount < 0:
                    raise ValueError(f"Invalid numeric value in record {index}")
                if not seconds.is_integer() or not 0 <= seconds < 172_800 or seconds < previous:
                    raise ValueError(f"Unexpected time in record {index}")
                previous = int(seconds)
                bucket = splits[split_for(previous)]
                bucket["rows"] += 1
                bucket["frauds"] += int(row[-1])
                distinct.add(hashlib.sha256(",".join(row).encode()).digest())
    total = sum(bucket["rows"] for bucket in splits.values())
    return {
        "csv_sha256": SHA256,
        "rows": total,
        "frauds": sum(bucket["frauds"] for bucket in splits.values()),
        "repeated_rows_after_first": total - len(distinct),
        "splits": splits,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 scripts/profile_source.py PATH_TO_ZIP")
    print(json.dumps(profile(Path(sys.argv[1])), indent=2))
