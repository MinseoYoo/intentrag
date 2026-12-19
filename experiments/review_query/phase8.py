"""Offline pilot diagnostics. Select on validation, replay on test."""

import json
from collections import Counter
from statistics import mean

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.multiclass import OneVsRestClassifier
from sklearn.preprocessing import StandardScaler

from .compare import hit, paired
from .metrics import metrics
from .plans import OUT, ROOT, rows, save, sha, write
from .rerank import DEST
from .router import PAID, decide, load_data, targets

G = "decomposition"


def rr(r):
    return 1 / r if r else 0


def failure_analysis(group):
    failed = [x for x in group if not x["success"]]
    return {
        "all_missed": len(failed),
        "hybrid_4_10": sum(4 <= x["ranks"]["hybrid"] <= 10 for x in failed),
        "other_only_4_10": sum(
            4 <= x["best"] <= 10 and x["ranks"]["hybrid"] > 10 for x in failed
        ),
        "outside10": sum(not x["best"] or x["best"] > 10 for x in failed),
        "by_category": Counter(x["category"] for x in failed),
        "same_top1_on_miss": sum(
            x["top10"]["bm25"][:1] == x["top10"]["dense"][:1] for x in failed
        ),
    }


def rerank(group):
    m = json.loads((DEST / "rerank_meta.json").read_text())
    if any(
        sha(f) != m[k]
        for f, k in [
            (DEST / "reranked.jsonl", "reranked"),
            (OUT / "rankings.jsonl", "rankings"),
            (OUT / "plans.jsonl", "plans"),
        ]
    ):
        raise ValueError("Rerank inputs changed")
    for row, x in zip(rows(DEST / "reranked.jsonl"), group, strict=True):
        if row["id"] != x["id"]:
            raise ValueError("ID mismatch")
        for k, ids in row["top10"].items():
            if sorted(ids) != sorted(x["top10"]["hybrid"]):
                raise ValueError("Candidate change")
            x["ranks"][k] = (
                ids.index(x["product"]) + 1
                if x["product"] in ids
                else x["ranks"]["hybrid"]
            )


def policies(train, group, arms):
    meta = json.loads((DEST / "features.json").read_text())
    if (
        sha(ROOT / "queries.jsonl") != meta["source"]
        or sha(DEST / "features.npz") != meta["features"]
    ):
        raise ValueError("Features changed")
    z = np.load(DEST / "features.npz")
    if z["ids"].tolist() != [x["id"] for x in train + group]:
        raise ValueError("Order mismatch")
    f = z["retrieval"]
    n = len(train)
    normalized = StandardScaler().fit(f[:n]).transform(f) / np.sqrt(f.shape[1])
    views = {
        "query": z["embedding"],
        "score": normalized[:, :10],
        "agreement": normalized[:, 10:15],
        "retrieval": normalized,
        "combined": np.column_stack([z["embedding"], normalized]),
    }
    actions = {}
    for view, matrix in views.items():
        x, t = matrix[:n], matrix[n:]
        multi = OneVsRestClassifier(LogisticRegression(max_iter=1000)).fit(
            x, targets(train, arms)
        )
        actions["multi/" + view] = decide(multi.predict_proba(t), arms, 0)
        for base in ("dense", "hybrid"):
            dh = np.array([hit(r["ranks"][G]) - hit(r["ranks"][base]) for r in train])
            dr = np.array([rr(r["ranks"][G]) - rr(r["ranks"][base]) for r in train])
            prob = (
                LogisticRegression(max_iter=1000).fit(x, dh > 0).predict_proba(t)[:, 1]
            )
            for kind, y in [
                ("binary", prob),
                ("hit_gain", Ridge(alpha=1).fit(x, dh).predict(t)),
                ("rr_gain", Ridge(alpha=1).fit(x, dr).predict(t)),
            ]:
                for threshold in (
                    (0.1, 0.15, 0.2, 0.25, 0.3, 0.5)
                    if kind == "binary"
                    else (0, 0.025, 0.05, 0.1)
                ):
                    actions[f"{kind}/{view}/{base}/{threshold}"] = [
                        G if s > threshold else base for s in y
                    ]
    return actions


def evaluate(group, choices):
    ranks = [x["ranks"][a] for x, a in zip(group, choices, strict=True)]
    return {
        **metrics(ranks),
        "llm_share": mean(
            a in PAID or a in ("facet_cross", "expanded_cross", "coverage")
            for a in choices
        ),
        "routes": Counter(choices),
    }


def matched(group, choices):
    # Exact expectation over all permutations of this policy's actions.
    counts = Counter(choices)
    n = len(group)

    def delta(x):
        return hit(x["ranks"][G]) - hit(x["ranks"]["dense"])

    return {
        "expected_hits": sum(
            count * mean(hit(x["ranks"][a]) for x in group)
            for a, count in counts.items()
        ),
        "observed_hits": sum(
            hit(x["ranks"][a]) for x, a in zip(group, choices, strict=True)
        ),
        "expected_mrr": sum(
            count * mean(rr(x["ranks"][a]) for x in group)
            for a, count in counts.items()
        )
        / n,
        "g_vs_dense": Counter(
            ("switch" if a == G else "stay") + str(delta(x))
            for x, a in zip(group, choices, strict=True)
        )
        if set(counts) <= {"dense", G}
        else None,
    }


def main():
    data, sets = load_data()
    val, test = data["validation"], data["test"]
    group = val + test
    rerank(group)
    actions = policies(data["train"], group, sets[1])
    fixed = ["dense", "hybrid", G, "cross", "expanded_cross", "facet_cross", "coverage"]
    for arm in fixed:
        actions[arm] = [arm] * len(group)
    scores = {k: evaluate(val, v[: len(val)]) for k, v in actions.items()}

    def choose(names, penalty=0):
        return max(
            names,
            key=lambda name: (
                scores[name]["hit@3"] - penalty * scores[name]["llm_share"],
                -scores[name]["llm_share"],
                scores[name]["mrr"],
            ),
        )

    selected = {
        k: choose([s for s in scores if s.startswith(k + "/")])
        for k in ("binary", "hit_gain", "rr_gain")
    }
    learned = [k for k in scores if "/" in k]
    selected.update(
        {
            "best": choose(learned),
            "cost": choose(learned, 0.05),
            "reranker": choose(fixed[3:]),
        }
    )
    for k in [*fixed, *[k for k in learned if k.startswith("multi/")]]:
        selected[k] = k
    save(DEST / "selection.json", {"choices": selected, "validation": scores})
    results = {
        k: evaluate(test, actions[name][len(val) :]) for k, name in selected.items()
    }
    pairs = []
    predictions = []
    for i, x in enumerate(test, len(val)):
        picked = {k: actions[name][i] for k, name in selected.items()}
        ranks = {k: x["ranks"][a] for k, a in picked.items()}
        pairs.append(
            ({"category": x["category"], "target_product_id": x["product"]}, ranks)
        )
        predictions.append({"id": x["id"], "routes": picked, "ranks": ranks})
    diffs = {
        a + "-" + b: paired(pairs, a, b)
        for a, b in [
            ("best", G),
            ("best", "dense"),
            ("cost", "dense"),
            ("multi/retrieval", "multi/query"),
            ("multi/combined", "multi/query"),
            ("reranker", "hybrid"),
            ("facet_cross", "cross"),
            ("coverage", "hybrid"),
            ("expanded_cross", "cross"),
        ]
    }
    failures = failure_analysis(test)
    save(
        DEST / "report.json",
        {
            "matched": {
                k: matched(test, actions[n][len(val) :]) for k, n in selected.items()
            },
            "failures": failures,
            "test": results,
            "paired": diffs,
            "choices": selected,
        },
    )
    write(DEST / "predictions.jsonl", predictions)
    print(failures)
    for k, n in selected.items():
        print(
            k,
            n,
            scores[n]["hit@3"],
            results[k]["hit@3"],
            round(results[k]["mrr"], 4),
            results[k]["llm_share"],
        )
    print(diffs)


if __name__ == "__main__":
    main()
