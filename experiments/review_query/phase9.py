"""Fixed comparisons for extra information, query budget and coverage pooling."""

import json
import random
from collections import defaultdict

import numpy as np

from intentrag.search import BM25

from .benchmark import index_inputs
from .build import norm
from .compare import paired
from .inputs9 import DEST, NEW
from .metrics import fuse, metrics
from .phase5 import retrieve, weak_facet
from .plans import OUT, ROOT, frozen, rows, save, sha, write
from .rerank import reorder
from .validate import check, verify_sources


def donors(qs):
    groups = defaultdict(lambda: defaultdict(set))
    for q in qs:
        groups[q["split"], q["category"]][q["target_product_id"]].add(
            q["source_review_id"]
        )
    mapping = {}
    for key, by_pid in sorted(groups.items()):
        ids = sorted(by_pid)
        check(len(ids) > 1, "Need multiple products")
        random.Random(str(key)).shuffle(ids)
        for i, p in enumerate(ids):
            for a, b in zip(sorted(by_pid[p]), sorted(by_pid[ids[i - 1]]), strict=True):
                mapping[a] = b
    return mapping


def run(root, qs, intents):
    docs, encode, vectors = index_inputs(root)
    index = BM25(docs)
    ids = defaultdict(list)
    for i, d in enumerate(docs):
        ids[d["product_id"]].append(i)
    donor = donors(qs)
    texts = []
    for q in qs:
        t = q["query"]
        p = q["plan"]
        rid = q["source_review_id"]
        texts.extend(
            [
                t,
                p["rewrite"],
                p["expand"],
                *p["facets"],
                t + " " + intents[rid],
                t + " " + intents[donor[rid]],
                t + " " + p["expand"],
                *[t + " " + s for s in p["facets"]],
            ]
        )
    emb = encode(texts)
    results = []
    for i, q in enumerate(qs):
        if i % 100 == 0:
            print(root, i, flush=True)
        j = i * 10
        vs = emb[j : j + 10]
        lookups = [
            retrieve(t, v, docs, vectors, index)
            for t, v in zip(texts[j : j + 10], vs, strict=True)
        ]
        raw, rewrite, expanded, a, b, oracle, shuffle, pred, first, second = [
            o for o, _ in lookups
        ]
        facets = fuse(a, b)
        evidence = [[lookups[t][1][pid] for t in [3, 4]] for pid in facets[:5]]
        weak = int(weak_facet(vectors[evidence] @ vs[3:5].T).argmin())
        follow = [first, second]
        orders = {
            "raw": raw,
            "rewrite": rewrite,
            "expansion": expanded,
            "predicted_add": pred,
            "review_add": oracle,
            "shuffled_add": shuffle,
            "generic2": fuse(raw, rewrite),
            "facets2": facets,
            "static3": fuse(facets, raw),
            "weak3": fuse(facets, follow[weak]),
            "strong3": fuse(facets, follow[1 - weak]),
        }
        top = raw[:10]
        sims = np.stack([(vectors[ids[pid]] @ vs[3:5].T).max(axis=0) for pid in top])
        for name, fn in [("min", np.min), ("mean", np.mean), ("max", np.max)]:
            orders[name] = reorder(top, fn(sims, axis=1)) + raw[10:]
        target = q["target_product_id"]
        results.append(
            {
                "id": q["query_id"],
                "donor": donor[q["source_review_id"]],
                "weak": weak,
                "ranks": {k: v.index(target) + 1 for k, v in orders.items()},
                "top10": {k: v[:10] for k, v in orders.items()},
            }
        )
    return results


def main():
    for path, h in json.loads((DEST / "lock.json").read_text()).items():
        check(sha(DEST / path) == h, "Changed inputs")
    catalog, source = verify_sources(NEW)
    source = {r["source_id"]: r for r in source}
    check(
        set(catalog).isdisjoint(p["product_id"] for p in rows(ROOT / "products.jsonl")),
        "Product leakage",
    )
    fresh = rows(NEW / "queries.jsonl")
    check(
        len(fresh) == len({norm(q["query"]) for q in fresh}) == 100,
        "Duplicate holdout queries",
    )
    for q in fresh:
        pid = source[q["source_review_id"]]["product_id"]
        check(
            q["target_product_id"] == pid and catalog[pid]["category"] == q["category"],
            "Bad source mapping",
        )
    run5 = json.loads((OUT / "run.json").read_text())
    for name in ("plans", "rankings"):
        check(run5[name] == sha(OUT / (name + ".jsonl")), "Phase 5 changed")
    plans = {p["id"]: p["plan"] for p in rows(OUT / "plans.jsonl")}
    pilot = [
        dict(q, plan=plans[q["query_id"]]) for q in frozen() if q["split"] != "train"
    ]
    intents = json.loads((DEST / "intents.json").read_text())
    output = run(ROOT, pilot, intents)
    before = {r["id"]: r["ranks"] for r in rows(OUT / "rankings.jsonl")}
    for row in output:
        for name, original in [
            ("raw", "hybrid"),
            ("facets2", "decomposition"),
            ("weak3", "iterative"),
        ]:
            check(
                row["ranks"][name] == before[row["id"]][original],
                "Replay mismatch " + row["id"] + " " + name,
            )
    output.extend(run(NEW, fresh, intents))
    write(DEST / "rankings.jsonl", output)
    report = {}
    for split in ("validation", "test", "holdout"):
        data = [
            (q, r["ranks"])
            for q, r in zip(pilot + fresh, output, strict=True)
            if q["split"] == split
        ]
        scores = {a: metrics([r[a] for _, r in data]) for a in data[0][1]}
        diffs = {
            a + "-" + b: paired(data, a, b)
            for a, b in [
                ("review_add", "raw"),
                ("review_add", "shuffled_add"),
                ("review_add", "predicted_add"),
                ("predicted_add", "raw"),
                ("facets2", "generic2"),
                ("weak3", "static3"),
                ("weak3", "strong3"),
                ("min", "mean"),
                ("min", "max"),
                ("min", "raw"),
            ]
        }
        report[split] = {"n": len(data), "scores": scores, "paired": diffs}
        print(split, {a: round(m["hit@3"] * 100, 2) for a, m in scores.items()})
    save(DEST / "scores.json", report)


if __name__ == "__main__":
    main()
