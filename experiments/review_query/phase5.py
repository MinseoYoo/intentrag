"""Phase 5. Frozen catalog, query-only planners, product RRF, local feedback."""

import json
from time import perf_counter

import numpy as np

from intentrag.search import BM25

from .benchmark import index_inputs
from .metrics import fuse
from .plans import OUT, ROOT, frozen, rows, save, sha, validate, write


def weak_facet(matrix):
    # Best of the two retrieved passages per candidate. Average over the top five.
    return matrix.max(axis=1).mean(axis=0)


def retrieve(query, vector, docs, vectors, index):
    lexical = list(dict.fromkeys(d["product_id"] for d in index.rank(query)))
    best = {}
    for i in np.argsort(-(vectors @ vector), kind="stable"):
        best.setdefault(docs[i]["product_id"], int(i))
    return fuse(lexical, list(best)), best


def main():
    qs = frozen()
    meta = json.loads((OUT / "plans.json").read_text())
    if meta["plans"] != sha(OUT / "plans.jsonl") or meta["queries"] != sha(
        ROOT / "queries.jsonl"
    ):
        raise ValueError("Plans changed")
    plans = rows(OUT / "plans.jsonl")
    by_id = {d["id"]: d for d in plans}
    if len(plans) != len(qs) or len(by_id) != len(qs):
        raise ValueError("Plan count")
    inputs = []
    for q in qs:
        row = by_id[q["query_id"]]
        if row["input"] != q["query"]:
            raise ValueError("Input mismatch")
        p = row["plan"]
        validate({"0": p}, ["0"])
        inputs.extend([p["rewrite"], p["expand"], *p["facets"]])
    docs, encode, vectors = index_inputs()
    index = BM25(docs)
    started = perf_counter()
    emb = encode(inputs)
    traces = []
    orders = []
    follow = []
    for i, q in enumerate(qs):
        if i % 200 == 0:
            print("First round", i, flush=True)
        j = 4 * i
        (e, _), (f, _), (u, bu), (v, bv) = [
            retrieve(inputs[t], emb[t], docs, vectors, index) for t in range(j, j + 4)
        ]
        g = fuse(u, v)
        evidence = [[bu[p], bv[p]] for p in g[:5]]
        scores = weak_facet(vectors[evidence] @ emb[j + 2 : j + 4].T)
        weak = int(scores.argmin())
        follow.append(q["query"] + " " + inputs[j + 2 + weak])
        traces.append(
            {
                "first": g[:5],
                "evidence": [[docs[k]["rid"] for k in ids] for ids in evidence],
                "coverage": scores.tolist(),
                "weak": weak,
                "follow": follow[-1],
            }
        )
        orders.append({"rewrite": e, "expansion": f, "decomposition": g})
    first = perf_counter()
    for order, query, vector in zip(orders, follow, encode(follow), strict=True):
        updated, _ = retrieve(query, vector, docs, vectors, index)
        order["iterative"] = fuse(order["decomposition"], updated)
    end = perf_counter()
    output = []
    for q, order, trace, base in zip(
        qs, orders, traces, rows(ROOT / "rankings.jsonl"), strict=True
    ):
        if base["id"] != q["query_id"]:
            raise ValueError("Baseline order")
        target = q["target_product_id"]
        output.append(
            {
                "id": q["query_id"],
                "ranks": {
                    **base["ranks"],
                    **{a: o.index(target) + 1 for a, o in order.items()},
                },
                "top10": {**base["top10"], **{a: o[:10] for a, o in order.items()}},
                "trace": trace,
            }
        )
    write(OUT / "rankings.jsonl", output)
    save(
        OUT / "run.json",
        {
            **meta,
            "rankings": sha(OUT / "rankings.jsonl"),
            "first_round_s": first - started,
            "feedback_s": end - first,
            "lookups": {
                "rewrite": 1,
                "expansion": 1,
                "decomposition": 2,
                "iterative": 3,
            },
        },
    )


if __name__ == "__main__":
    main()
