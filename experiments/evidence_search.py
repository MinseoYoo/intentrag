"""Development-only known-evidence retrieval on the real English review corpus."""

import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from intentrag.search import (
    BM25,
    QUERIES,
    tokens,  # noqa: F401 - compatibility import
)
from pilot.sony.audit import rows
from pilot.sony.extract import MODELS


def evaluate(reviews, examples, additional=None):
    index = BM25(reviews)
    known = defaultdict(dict)
    targets = {r["line"]: r["model"] for r in reviews}
    for x in examples:
        line = int(x["line"])
        if targets.get(line) != x["model"]:
            raise ValueError("model mismatch")
        key = (x["aspect"], x["model"])
        if x["decision"] in known[key]:
            raise ValueError("duplicate example")
        known[key][x["decision"]] = line
    result = {
        "scope": "development only, incomplete judgments",
        "queries": QUERIES,
        "k1": index.k1,
        "b": index.b,
        "n": len(reviews),
        "runs": {},
    }
    ranked = {a: index.rank(q) for a, q in QUERIES.items()}
    named = BM25([{**r, "text": r["model"] + " " + r["text"]} for r in reviews])
    additional = additional or {}
    for method in ["global", "model_terms", "by_model", *additional]:
        cases = []
        for a, ranking in ranked.items():
            for model in MODELS:
                labels = known[a, model]
                if set(labels) != {"negative", "positive"}:
                    raise ValueError("missing examples")
                if method in additional:
                    pool = additional[method][a, model]
                elif method == "model_terms":
                    pool = named.rank(model + " " + QUERIES[a])
                elif method == "by_model":
                    pool = [r for r in ranking if r["model"] == model]
                else:
                    pool = ranking
                ranks = {r["line"]: i for i, r in enumerate(pool, 1)}
                cases.append(
                    {
                        "aspect": a,
                        "model": model,
                        "positions": {
                            sign: ranks.get(line) for sign, line in labels.items()
                        },
                        "top20": [x["line"] for x in pool[:20]],
                    }
                )
        metrics = {}
        for k in [5, 20]:
            counts = [
                sum(rank is not None and rank <= k for rank in c["positions"].values())
                for c in cases
            ]
            metrics[str(k)] = {
                "found": sum(counts),
                "any": sum(n > 0 for n in counts),
                "both": counts.count(2),
            }
        result["runs"][method] = {"metrics": metrics, "cases": cases}
    return result


if __name__ == "__main__":
    path = Path(sys.argv[1])
    examples = Path(__file__).resolve().parents[1] / "pilot/sony/aspect_examples.csv"
    with examples.open() as f:
        report = evaluate(rows(path), csv.DictReader(f))
    report["sha256"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (path, examples)
    }
    print(json.dumps(report, indent=2))
