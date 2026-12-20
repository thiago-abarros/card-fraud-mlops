import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
import pandas as pd
import requests

from card_fraud.contracts import HEADER, SOURCE_SHA, Source, digest, namespace

URL = (
    "https://www.kaggle.com/api/v1/datasets/download/mlg-ulb/creditcardfraud?datasetVersionNumber=3"
)


class TemporaryFailure(Exception):
    """Only these failures are eligible for retries."""


def download(path: Path):
    try:
        with requests.get(URL, stream=True, timeout=(10, 60)) as response:
            code = response.status_code
            if code == 429 or 500 <= code < 600:
                raise TemporaryFailure(f"Source HTTP {code}")
            if code != 200:
                raise ValueError(f"Source HTTP {code}")
            with path.open("wb") as stream:
                for chunk in response.iter_content(1024 * 1024):
                    stream.write(chunk)
                    if stream.tell() > 90_000_000:
                        raise ValueError("Archive too large")
    except requests.RequestException:
        raise TemporaryFailure("Source connection interrupted") from None


def demo_csv(path: Path):
    rng = np.random.default_rng(42)
    n = 12000
    data = pd.DataFrame(rng.normal(size=(n, 28)), columns=HEADER[1:29])
    data["Time"] = np.arange(n) * 14
    data["Amount"] = rng.lognormal(3, 1, n).round(2)
    data["Class"] = (np.arange(n) % 250 == 1).astype(int)
    data.loc[data.Class == 1, ["V1", "V4"]] += 9
    data[HEADER].to_csv(path, index=False)


def unpack(archive: Path, target: Path):
    with ZipFile(archive) as zipped:
        info = zipped.getinfo("creditcard.csv")
        if info.file_size != 150_828_752:
            raise ValueError("Unexpected CSV size")
        with zipped.open(info) as source, target.open("wb") as output:
            shutil.copyfileobj(source, output)
    if digest(target) != SOURCE_SHA:
        raise ValueError("Unapproved source checksum")


def ingest(source: Source, refresh: bool = False) -> str:
    root = Path(os.environ["LAKE"]) / namespace(source) / "bronze"
    root.mkdir(parents=True, exist_ok=True)
    known = root / f"{SOURCE_SHA}.csv"
    if source == "kaggle" and not refresh and known.exists() and digest(known) == SOURCE_SHA:
        return str(known)
    with TemporaryDirectory(dir=root) as tmp:
        csv = Path(tmp) / "raw.csv"
        if source == "demo":
            demo_csv(csv)
        else:
            archive = Path(os.environ["LOCAL_ZIP"])
            if source == "kaggle":
                archive = Path(tmp) / "source.zip"
                download(archive)
            unpack(archive, csv)
        checksum = digest(csv)
        target = root / f"{checksum}.csv"
        if not target.exists() or digest(target) != checksum:
            csv.replace(target)
        return str(target)
