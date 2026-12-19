"""Phase 6: offline oracle ceilings and multi-label supervision."""

import json
from collections import Counter, defaultdict
from itertools import combinations

from .metrics import metrics
from .plans import OUT, ROOT, frozen, rows, save, sha, write

ARMS = (
    "bm25",
    "dense",
    "hybrid",
    "cross",
    "rewrite",
    "expansion",
    "decomposition",
    "iterative",
)
DEST = ROOT / "phase6"


def best_rank(ranks, arms=ARMS):
    return min((ranks[a] for a in arms if ranks[a] > 0), default=0)


def record(q, r):
    ranks = r["ranks"]
    if (
        r["id"] != q["query_id"]
        or set(ranks) != set(ARMS)
        or any(type(x) != int or not 0 <= x <= 100 for x in ranks.values())
    ):
        raise ValueError("Invalid ranking")
    winners = [a for a in ARMS if 0 < ranks[a] <= 3]
    return {
        "id": r["id"],
        "query": q["query"],
        "split": q["split"],
        "type": q["query_type"],
        "category": q["category"],
        "product": q["target_product_id"],
        "ranks": ranks,
        "best": best_rank(ranks),
        "failure_band": None
        if winners
        else ("rank4_10" if 0 < best_rank(ranks) <= 10 else "outside10"),
        "top10": r["top10"],
        "success": winners,
        "target": winners[0] if winners else "unresolved",
    }


def ceiling(group, arms):
    return metrics([best_rank(x["ranks"], arms) for x in group])


def summarize(group):
    hits = {a: {x["id"] for x in group if a in x["success"]} for a in ARMS}
    failed = [x for x in group if not x["success"]]
    return {
        "n": len(group),
        "oracle": ceiling(group, ARMS),
        "local": ceiling(group, ARMS[:4]),
        "planner_only_hits": sum(
            bool(x["success"]) and x["target"] in ARMS[4:] for x in group
        ),
        "targets": Counter(x["target"] for x in group),
        "unique": {a: sum(x["success"] == [a] for x in group) for a in ARMS},
        "pairs": {
            a + "+" + b: {
                "both": len(hits[a] & hits[b]),
                "either": len(hits[a] | hits[b]),
            }
            for a, b in combinations(ARMS, 2)
        },
        "failures": {
            "rank4_10": sum(4 <= x["best"] <= 10 for x in failed),
            "outside10": sum(not x["best"] or x["best"] > 10 for x in failed),
        },
    }


def main():
    qs = frozen()
    run = json.loads((OUT / "run.json").read_text())
    if (
        sha(OUT / "rankings.jsonl") != run["rankings"]
        or sha(ROOT / "queries.jsonl") != run["queries"]
    ):
        raise ValueError("Hash mismatch")
    groups = defaultdict(list)
    splits = {}
    for q, r in zip(qs, rows(OUT / "rankings.jsonl"), strict=True):
        x = record(q, r)
        if splits.setdefault(x["product"], x["split"]) != x["split"]:
            raise ValueError("Product leakage")
        for key in ("overall", x["type"], x["category"]):
            groups[x["split"] + "/" + key].append(x)
    DEST.mkdir(exist_ok=True)
    summary = {k: summarize(v) for k, v in groups.items()}
    train = groups["train/overall"]
    selected = {}
    for size in range(1, 9):
        choice = max(
            combinations(ARMS, size), key=lambda arms: ceiling(train, arms)["hit@3"]
        )
        selected[str(size)] = {
            "arms": choice,
            **{
                s: ceiling(groups[s + "/overall"], choice)["hit@3"]
                for s in ("train", "validation", "test")
            },
        }
    for split in ("train", "validation", "test"):
        group = groups[split + "/overall"]
        write(
            DEST / (split + ".jsonl"),
            [{k: x[k] for k in ("id", "query", "target", "success")} for x in group],
        )
        write(
            DEST / (split + "-failures.jsonl"), [x for x in group if not x["success"]]
        )
        print(
            split,
            {k: v for k, v in summary[split + "/overall"].items() if k != "pairs"},
        )
    save(
        DEST / "oracle.json",
        {
            "rankings_hash": run["rankings"],
            "priority": ARMS,
            "groups": summary,
            "train_selected": selected,
        },
    )
    print(selected)


if __name__ == "__main__":
    main()
