"""Paired product bootstrap preserving the category mix."""

import json
import random
from collections import Counter, defaultdict
from statistics import mean

from .metrics import metrics
from .plans import OUT, ROOT, frozen, rows, save, sha


def hit(r):
    return int(0 < r <= 3)


def paired(test, a, b):
    grouped = defaultdict(lambda: defaultdict(list))
    diffs = []
    for q, r in test:
        d = hit(r[a]) - hit(r[b])
        grouped[q["category"]][q["target_product_id"]].append(d)
        diffs.append(d)
    means = [[mean(g) for g in cat.values()] for cat in grouped.values()]
    rng = random.Random(42)
    samples = sorted(
        sum(sum(rng.choices(g, k=len(g))) for g in means) / sum(map(len, means))
        for _ in range(5000)
    )
    return {
        "delta": mean(diffs),
        "ci95": [samples[125], samples[4874]],
        "wins": diffs.count(1),
        "losses": diffs.count(-1),
    }


def main():
    qs = frozen()
    run = json.loads((OUT / "run.json").read_text())
    if run["rankings"] != sha(OUT / "rankings.jsonl") or run["queries"] != sha(
        ROOT / "queries.jsonl"
    ):
        raise ValueError("Stale inputs")
    groups = defaultdict(list)
    test = []
    for q, r in zip(qs, rows(OUT / "rankings.jsonl"), strict=True):
        if q["query_id"] != r["id"]:
            raise ValueError("ID mismatch")
        for arm, rank in r["ranks"].items():
            ids = r["top10"][arm]
            pid = q["target_product_id"]
            if len(ids) != len(set(ids)) or (
                ids.index(pid) + 1 if pid in ids else 0
            ) != (rank if rank <= 10 else 0):
                raise ValueError("Rank mismatch")
        for key in ("overall", q["query_type"], q["category"]):
            groups[q["split"] + "/" + key].append(r["ranks"])
        if q["split"] == "test":
            test.append((q, r["ranks"]))
    summary = {
        name: {"n": len(g), **{a: metrics([r[a] for r in g]) for a in g[0]}}
        for name, g in groups.items()
    }
    baseline = json.loads((ROOT / "scores.json").read_text())["groups"]
    for name, group in baseline.items():
        if any(summary[name][k] != v for k, v in group.items()):
            raise ValueError("Baseline changed")
    pairs = [
        ("rewrite", "hybrid"),
        ("expansion", "rewrite"),
        ("decomposition", "expansion"),
        ("iterative", "decomposition"),
    ]
    pairs.extend(
        (a, b)
        for a in ("rewrite", "expansion", "decomposition", "iterative")
        for b in ("dense", "hybrid")
    )
    stats = {a + "-" + b: paired(test, a, b) for a, b in dict.fromkeys(pairs)}
    usage = rows(OUT / "usage.jsonl")
    tokens = Counter()
    for u in usage:
        for k in ("prompt_tokens", "completion_tokens"):
            tokens[k] += u["usage"].get(k, 0)
    save(
        OUT / "scores.json",
        {
            "run": run,
            "groups": summary,
            "paired": stats,
            "logged_requests": len(usage),
            "tokens": tokens,
        },
    )
    print(summary["test/overall"], stats, tokens)


if __name__ == "__main__":
    main()
