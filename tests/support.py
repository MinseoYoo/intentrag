"""Isolated catalog fixtures; never require or copy the local review corpus."""

import json
import shutil
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


def catalog_root(test):
    temporary = tempfile.TemporaryDirectory(prefix="intentrag-test-")
    test.addCleanup(temporary.cleanup)
    root = Path(temporary.name)
    shutil.copytree(PROJECT / "data", root / "data")
    reviews = root / "runs/full/reviews.jsonl"
    reviews.parent.mkdir(parents=True)
    # Fictional text for deterministic control-flow tests, not recommendation gold.
    records = [
        {
            "rid": f"synthetic-{model}-{i}", "model": model, "line": i,
            "text": "Synthetic fixture: comfortable hours, multipoint connection, wind call.",
        }
        for model in ("WF-1000XM4", "WF-C500", "WF-LS900N")
        for i in range(3)
    ]
    reviews.write_text("".join(json.dumps(r) + "\n" for r in records))
    return root
