"""Independent rank checks and product-clustered test diagnostics."""

import json
import random
from collections import defaultdict
from statistics import mean

from .build import ROOT, rows, save, sha
from .validate import check


def main():
    test = {}
    qhash = sha(ROOT / "queries.jsonl")
    scores = json.loads((ROOT / "scores.json").read_text())
    check(scores["queries_hash"] == qhash, "Stale scores")
    bad = set()
    if (ROOT / "semantic.json").exists():
        audit = json.loads((ROOT / "semantic.json").read_text())
        check(audit["queries_hash"] == qhash, "Stale audit")
        bad = {
            rid + "-" + t
            for rid, items in audit["sample"].items()
            for t, d in items.items()
            if not d["grounded"] or not d["natural"]
        }
    for q, r in zip(
        rows(ROOT / "queries.jsonl"), rows(ROOT / "rankings.jsonl"), strict=True
    ):
        check(q["query_id"] == r["id"], "Mismatched order")
        for a, ids in r["top10"].items():
            check(len(ids) == len(set(ids)), "Duplicate products")
            rank = r["ranks"][a]
            check(
                (
                    ids.index(q["target_product_id"]) + 1
                    if q["target_product_id"] in ids
                    else 0
                )
                == (rank if rank <= 10 else 0),
                "Wrong rank",
            )
        if q["split"] == "test":
            test[r["id"]] = (q, r)

    def hit(r, a):
        return int(0 < r["ranks"][a] <= 3)

    result = {}
    for a in ("bm25", "dense", "hybrid", "cross"):
        by_pid = defaultdict(list)
        for q, r in test.values():
            by_pid[q["target_product_id"]].append(hit(r, a))
        rng = random.Random(42)
        values = [mean(g) for g in by_pid.values()]
        boot = sorted(
            sum(rng.choices(values, k=len(values))) / len(values) for _ in range(5000)
        )
        result[a] = {
            "hit3": mean(values),
            "ci95": [boot[125], boot[4874]],
            "without_flags": mean(
                hit(r, a) for k, (_, r) in test.items() if k not in bad
            ),
        }
        check(
            result[a]["hit3"] == scores["groups"]["test/overall"][a]["hit@3"],
            "Wrong aggregate",
        )
    save(
        ROOT / "diagnostics.json",
        {"flagged": sorted(bad), "test": result, "queries_hash": qhash},
    )
    print(result)


if __name__ == "__main__":
    main()
