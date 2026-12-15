"""Replay historical API plans with the clause guard."""

import json
from pathlib import Path

from archive.experiments.p0 import Search, decode, score, summarize
from archive.experiments.p0_design import KINDS
from experiments.purpose_guard import grounded


def replay(engine, rows):
    output = {}
    for k in KINDS:
        cases = []
        for row in rows:
            try:
                plan = decode(row["responses"][k]["raw"], k)
            except ValueError:
                plan = None
            checked, _, question = (
                grounded(row["query"], plan) if plan else (None, {}, None)
            )
            result = score(engine, row, checked, validate=False)
            if question:
                result["status"] = "clarify"
            cases.append(result)
        output[k] = summarize(cases)
    return output


if __name__ == "__main__":
    root = Path("experiments/results")
    archived = Path("archive/experiments/results")
    e = Search(Path("runs/full/reviews.jsonl"))
    old = json.loads((archived / "p0-followup.json").read_text())
    for (i, k), response in zip(old["jobs"], old["responses"], strict=True):
        old["tasks"][i].setdefault("responses", {})[k] = response
    result = {
        p: replay(e, data)
        for p, data in [
            ("120", json.loads((root / "p0-records.json").read_text())["rows"]),
            ("12", old["tasks"]),
        ]
    }
    print(json.dumps(result, indent=2))
