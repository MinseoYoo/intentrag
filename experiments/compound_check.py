"""Reproduce first-pass scores, then isolate extra-node errors on the same plans."""

import json
from pathlib import Path

from intentrag.plan import prune

from .compound import execute, parse
from .compound_run import TASKS, freeze, reference, report, scope
from .sony_mixed import resolve
from .sony_routes import prepare


def verify(archive, engine, prior):
    design = json.loads(json.dumps(freeze(engine, prior)))
    if archive["design"] != design:
        raise ValueError("design mismatch")
    records = []
    for row, hashes in zip(archive["cases"], design["hashes"], strict=True):
        records.append({})
        for k, d in row.items():
            if d["prompt_sha256"] != hashes[k]:
                raise ValueError("prompt mismatch")
            records[-1][k] = {
                field: d[field]
                for field in ("model", "prompt_sha256", "raw", "ms", "usage")
            }
    replay = json.loads(json.dumps(report(engine, records)))
    if any(archive[k] != v for k, v in replay.items()):
        raise ValueError("score mismatch")


def analyze(archive, engine):
    output = {}
    for k in ("graph", "flat"):
        data = []
        for task, row in zip(TASKS, archive["cases"], strict=True):
            q, rules, filters, targets = task
            d = row[k]
            plan = prune(q, parse(d["raw"], k))
            trace = execute(engine, resolve(q), plan)
            metrics = scope(trace, targets)
            unrequested = sum(
                len(docs)
                for a, docs in d["trace"]["reviews"].items()
                if a not in targets
            )
            data.append(
                {
                    "ok": plan == reference(rules, filters) and metrics["scope_ok"],
                    "original_unrequested": unrequested,
                    "original_wrong_model": d["off_target"] - unrequested,
                    **metrics,
                }
            )
        output[k] = {
            "totals": {
                key: sum(d[key] for d in data)
                for key in (
                    "original_unrequested",
                    "original_wrong_model",
                    "ok",
                    "rows",
                    "off_target",
                )
            },
            "cases": data,
        }
    return output


if __name__ == "__main__":
    archive = json.loads(Path("archive/experiments/results/compound-v1.json").read_text())
    engine, _, prior = prepare(Path("runs/full/reviews.jsonl"))
    verify(archive, engine, prior)
    print(json.dumps(analyze(archive, engine), indent=2))
