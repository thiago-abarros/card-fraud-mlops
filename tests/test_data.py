import json
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from card_fraud import feature_store
from card_fraud.contracts import FEATURES, HEADER
from card_fraud.data import layers, source


def test_boundaries():
    assert list(layers.window(np.array([86399, 86400, 129599, 129600]))) == [
        "train",
        "validation",
        "validation",
        "test",
    ]


def test_preserve_two_transactions_with_same_values(tmp_path):
    raw = pd.DataFrame([[0] * 31] * 2, columns=HEADER)
    result = layers.normalize(raw, "abc", tmp_path / "bad")
    assert result.transaction_id.tolist() == ["abc:1", "abc:2"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("Class", 2),
        ("Amount", -1),
        ("Amount", 0.005),
        ("Time", 172800),
        ("Time", 0.3),
        ("V2", np.nan),
        ("V3", np.inf),
    ],
)
def test_quarantine_without_payload(tmp_path, field, value):
    raw = pd.DataFrame([[0.0] * 31], columns=HEADER)
    raw[field] = value
    path = tmp_path / "bad"
    with pytest.raises(ValueError, match="Quarantined"):
        layers.normalize(raw, "abc", path)
    assert json.loads(path.read_text()) == {"source": "abc", "records": [1], "code": "INVALID_ROW"}


def test_demo_replay_and_corruption(tmp_path, monkeypatch):
    monkeypatch.setenv("LAKE", str(tmp_path))
    csv = source.ingest("demo")
    assert source.ingest("demo") == csv
    manifest = layers.gold(csv, layers.silver(csv), "a")
    other = layers.silver(csv)
    replay = layers.gold(csv, other, "b")
    assert layers.content_digests(replay) == layers.content_digests(manifest)
    layers.discard_unpublished(other)
    assert layers.intact(manifest)
    seen = set()
    for window in ("train", "validation", "test"):
        x, y = feature_store.offline(manifest, window)
        assert x.index.equals(y.index)
        assert list(x.columns) == FEATURES and not seen.intersection(x.index)
        seen.update(x.index)
    assert len(seen) == 12000
    from pathlib import Path

    Path(csv).write_bytes(b"broken")
    assert not layers.intact(manifest)
    with pytest.raises(ValueError, match="changed"):
        layers.silver(csv)


@pytest.mark.parametrize(
    "code,error",
    [(403, ValueError), (429, source.TemporaryFailure), (503, source.TemporaryFailure)],
)
def test_failure_classification(tmp_path, monkeypatch, code, error):
    response = MagicMock()
    response.__enter__.return_value.status_code = code
    monkeypatch.setattr(source.requests, "get", lambda *args, **kwargs: response)
    with pytest.raises(error):
        source.download(tmp_path / "broken")


def test_reject_wrong_archive(tmp_path):
    from zipfile import ZipFile

    path = tmp_path / "invalid.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("creditcard.csv", "unexpected data")
    with pytest.raises(ValueError, match="size"):
        source.unpack(path, tmp_path / "out")
