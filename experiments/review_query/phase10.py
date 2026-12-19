"""Offline budgeted replay. Only original query and retrieved reviews inform routing."""

import json
import math
import random
from collections import Counter, defaultdict
from statistics import mean, pstdev

from intentrag.search import tokens

from .compare import hit, paired
from .plans import ROOT, frozen, rows, save, sha, write

BASE = ROOT / "phase9"
OUT = ROOT / "phase10"


def evidence(root):
    reviews = defaultdict(list)
    freq = Counter()
    for row in rows(root / "retrieval_reviews.jsonl"):
        terms = set(tokens(row["text"]))
        reviews[row["product_id"]].append(terms)
        freq.update(terms)
    n = sum(map(len, reviews.values()))

    def features(query, top):
        weights = {t: math.log((n + 1) / (freq[t] + 1)) for t in tokens(query)}
        total = sum(weights.values()) or 1
        best, support = [], []
        for pid in top:
            scores = [
                sum(w for t, w in weights.items() if t in doc) / total
                for doc in reviews[pid]
            ]
            best.append(max(scores))
            support.append(mean(scores))
        vector = []
        for x in (best, support):
            vector.extend([x[0], mean(x[:3]), max(x[3:]) - max(x[:3]), pstdev(x)])
        return vector

    return features


def fit(train):
    # Fixed 40 nearest neighbours, standardized using calibration data alone.
    scales = [pstdev(col) or 1 for col in zip(*(x for x, _ in train), strict=True)]

    def predict(x):
        distances = [
            sum(((a - b) / s) ** 2 for a, b, s in zip(x, z, scales, strict=True))
            for z, _ in train
        ]
        return mean(
            train[i][1]
            for i in sorted(range(len(train)), key=distances.__getitem__)[:40]
        )

    return predict


def evaluate(group):
    n = len(group)
    k = n // 2
    chosen = set(sorted(range(n), key=lambda i: -group[i]["score"])[:k])
    gains = []
    data = []
    for i, r in enumerate(group):
        r["selected"] = i in chosen
        r["adaptive"] = r["mean"] if r["selected"] else r["raw"]
        gains.append(hit(r["mean"]) - hit(r["raw"]))
        data.append((r, r))
    rates = {a: mean(hit(r[a]) for r in group) for a in ("raw", "mean", "adaptive")}
    rates["oracle"] = rates["raw"] + sum(sorted(gains, reverse=True)[:k]) / n
    rates["random"] = rates["raw"] + mean(gains) * k / n
    rng = random.Random(42)
    observed = sum(gains[i] for i in chosen)
    exceed = sum(sum(rng.sample(gains, k)) >= observed for _ in range(10000))
    return {
        "n": n,
        "budget": k,
        "rates": rates,
        "help": gains.count(1),
        "harm": gains.count(-1),
        "random_tail": (1 + exceed) / 10001,
        "vs_raw": paired(data, "adaptive", "raw"),
        "vs_mean": paired(data, "adaptive", "mean"),
    }


def main():
    for path, h in json.loads((BASE / "lock.json").read_text()).items():
        if sha(BASE / path) != h:
            raise ValueError(path)
    qs = [q for q in frozen() if q["split"] != "train"] + rows(
        BASE / "holdout/queries.jsonl"
    )
    indices = {False: evidence(ROOT), True: evidence(BASE / "holdout")}
    groups = defaultdict(list)
    products = defaultdict(set)
    for q, r in zip(qs, rows(BASE / "rankings.jsonl"), strict=True):
        split = q["split"]
        pid = q["target_product_id"]
        products[split].add(pid)
        top = r["top10"]["raw"]
        if (
            q["query_id"] != r["id"]
            or len(set(top)) != 10
            or set(top) != set(r["top10"]["mean"])
        ):
            raise ValueError(r["id"])
        for a in ("raw", "mean"):
            order = r["top10"][a]
            if min(r["ranks"][a], 11) != (order.index(pid) + 1 if pid in order else 11):
                raise ValueError("Inconsistent rank")
        x = indices[split == "holdout"](q["query"], top)
        groups[split].append(
            {
                "id": r["id"],
                "category": q["category"],
                "target_product_id": pid,
                "x": x,
                "raw": r["ranks"]["raw"],
                "mean": r["ranks"]["mean"],
            }
        )
    if sum(map(len, products.values())) != len(set.union(*products.values())) or [
        len(groups[s]) for s in ("validation", "test", "holdout")
    ] != [200, 200, 100]:
        raise ValueError("Split mismatch")
    predict = fit(
        [(r["x"], hit(r["mean"]) - hit(r["raw"])) for r in groups["validation"]]
    )
    OUT.mkdir(exist_ok=True)
    report = {}
    for split in ("test", "holdout"):
        for r in groups[split]:
            r["score"] = predict(r["x"])
        report[split] = evaluate(groups[split])
        write(OUT / (split + ".jsonl"), groups[split])
    save(OUT / "scores.json", report)
    print(report)


if __name__ == "__main__":
    main()
