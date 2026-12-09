"""
golden_loader.py
================
Loads the golden sets from ``goldens/*.json``. Tests never define goldens in code.

Set ``EVALS_LIMIT=N`` to run a cheap smoke pass on N evenly spaced goldens per set.
"""

import os
from pathlib import Path
from typing import Any

from deepeval.dataset import EvaluationDataset, Golden

GOLDENS_DIR = Path(__file__).resolve().parent.parent / "goldens"


def golden_path(name: str) -> Path:
    return GOLDENS_DIR / f"{name}.json"


def load_dataset(name: str) -> EvaluationDataset:
    dataset = EvaluationDataset()
    dataset.add_goldens_from_json_file(file_path=str(golden_path(name)))
    return dataset


def load_goldens(name: str) -> list[Golden]:
    goldens = list(load_dataset(name).goldens)
    limit = int(os.getenv("EVALS_LIMIT", "0"))
    if 0 < limit < len(goldens):
        step = len(goldens) / limit
        goldens = [goldens[int(index * step)] for index in range(limit)]
    return goldens


def meta(golden: Golden, key: str, default: Any = None) -> Any:
    return (golden.additional_metadata or {}).get(key, default)


def golden_id(golden: Golden) -> str:
    return meta(golden, "id") or golden.input


def reviewed_synthesized() -> list[Golden]:
    """Synthesized goldens count only after a human set ``reviewed`` to true."""
    return [golden for golden in load_goldens("synthesized") if meta(golden, "reviewed") is True]
