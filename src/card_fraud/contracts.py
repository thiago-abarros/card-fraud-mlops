import hashlib
from pathlib import Path
from typing import Literal

Namespace = Literal["demo", "real"]
Source = Literal["demo", "local", "kaggle"]
COMPONENTS = [f"v{i}" for i in range(1, 29)]
FEATURES = ["amount", *COMPONENTS]
VIEW = "transaction_risk_v1"
WINDOWS = ("train", "validation", "test")
HEADER = ["Time", *(v.upper() for v in COMPONENTS), "Amount", "Class"]
SOURCE_SHA = "76274b691b16a6c49d3f159c883398e03ccd6d1ee12d9d8ee38f4b4b98551a89"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprint(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def revision(folder: str) -> str:
    root = Path(__file__).parent
    files = [
        Path("uv.lock"),
        root / "contracts.py",
        root / "feature_store.py",
        *sorted((root / folder).glob("*.py")),
    ]
    return fingerprint(*(digest(path) for path in files))


def namespace(source: Source) -> Namespace:
    return "demo" if source == "demo" else "real"


def registry_name(space: Namespace) -> str:
    return f"card-fraud-{space}"
