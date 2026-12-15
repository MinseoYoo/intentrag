"""RQ1 oracle, RQ2 binding ablation and RQ3 actual policies on the same requests."""

import hashlib
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from experiments.routes import ROUTES, Engine, grade


def summary(rows):
    return {
        "n": len(rows),
        "completion": mean(r["success"] for r in rows),
        "coverage": mean(r["coverage"] for r in rows),
        "calls": mean(r["calls"] for r in rows),
        "median_ms": median(r["ms"] for r in rows),
        "p95_ms": sorted(r["ms"] for r in rows)[math.ceil(0.95 * len(rows)) - 1],
    }


def paired(a, b):
    groups = defaultdict(list)
    for x, y in zip(a, b, strict=True):
        assert (x["query"], x["family"]) == (y["query"], y["family"])
        groups[x["family"]].append(x["success"] - y["success"])
    rng = random.Random(42)
    blocks = list(groups.values())
    sims = sorted(
        mean(v for g in rng.choices(blocks, k=len(blocks)) for v in g)
        for _ in range(2000)
    )
    diffs = [v for g in blocks for v in g]
    return {
        "delta": mean(diffs),
        "wins": diffs.count(1),
        "ties": diffs.count(0),
        "losses": diffs.count(-1),
        "ci95": [sims[49], sims[1949]],
        "families": len(groups),
    }


def experiment(data):
    engine = Engine(data["products"])
    dev = [r for r in data["queries"] if r[0] == "dev"]
    test = [r for r in data["queries"] if r[0] == "test"]
    if not dev or not test or len(dev) + len(test) != len(data["queries"]):
        raise ValueError("invalid split")
    if {r[3] for r in dev} & {r[3] for r in test}:
        raise ValueError("query leakage")
    if {r[1] for r in dev} & {r[1] for r in test}:
        raise ValueError("family leakage")

    def execute(row, method, **kw):
        split, family, kind, q, gold = row
        return dict(
            grade(engine.run(q, method, **kw), gold),
            split=split,
            family=family,
            kind=kind,
        )

    train = {m: [execute(r, m) for r in dev] for m in ROUTES}

    def rank(rows):
        return (sum(r["success"] for r in rows), -sum(r["calls"] for r in rows))

    fixed = max(train, key=lambda m: rank(train[m]))
    runs = {m: [execute(r, m) for r in test] for m in (*ROUTES, "llama", "intent")}
    runs["blocked"] = [
        dict(execute(r, "intent", block=True, frozen=x["route"]), method="blocked")
        for r, x in zip(test, runs["intent"])
    ]
    oracle = [
        max(group, key=lambda r: rank([r])) for group in zip(*(runs[m] for m in ROUTES))
    ]
    base = runs[fixed]
    gap = paired(oracle, base)
    gain = paired(runs["intent"], base)
    types = {}
    for kind in sorted({r[2] for r in test}):
        sub = {m: [x for x in rows if x["kind"] == kind] for m, rows in runs.items()}
        types[kind] = {
            "metrics": {m: summary(rows) for m, rows in sub.items()},
            "binding": paired(sub["intent"], sub["blocked"]),
        }
    report = {
        "fixed": fixed,
        "RQ1": gap,
        "RQ2": paired(runs["intent"], runs["blocked"]),
        "RQ3": gain,
        "intent_vs_unified": paired(runs["intent"], runs["unified"]),
        "intent_vs_llama": paired(runs["intent"], runs["llama"]),
        "dev": {m: summary(v) for m, v in train.items()},
        "oracle_routes": [r["route"] for r in oracle],
        "recovery": gain["delta"] / gap["delta"] if gap["delta"] else None,
        "overall": {m: summary(v) for m, v in dict(runs, oracle=oracle).items()},
        "by_type": types,
    }
    return report, [
        x for group in (train, runs) for rows in group.values() for x in rows
    ]


if __name__ == "__main__":
    source, out = map(Path, sys.argv[1:])
    raw = source.read_bytes()
    report, logs = experiment(json.loads(raw))
    report.update(input_sha256=hashlib.sha256(raw).hexdigest(), input=source.name)
    out.mkdir(parents=True, exist_ok=False)
    (out / "report.json").write_text(json.dumps(report, indent=2))
    (out / "trace.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in logs)
    )
    print({k: report[k] for k in ["fixed", "RQ1", "RQ2", "RQ3", "recovery"]})
