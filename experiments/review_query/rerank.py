"""Phase 8D: rerank only the frozen hybrid top ten, retain the original tail."""

import json
from collections import defaultdict

import numpy as np
from sentence_transformers import CrossEncoder

from .benchmark import CROSS, CROSS_REV, index_inputs
from .plans import OUT, ROOT, rows, save, sha, write
from .router import load_data

DEST = ROOT / "phase8"


def reorder(ids, scores):
    if (
        len(ids) != len(scores)
        or len(set(ids)) != len(ids)
        or not np.isfinite(scores).all()
    ):
        raise ValueError("Invalid candidates")
    return [ids[i] for i in np.argsort(-np.asarray(scores), kind="stable")]


def main():
    data, _ = load_data()
    run = json.loads((OUT / "run.json").read_text())
    if sha(OUT / "plans.jsonl") != run["plans"]:
        raise ValueError("Changed plans")
    plans = {p["id"]: p for p in rows(OUT / "plans.jsonl")}
    DEST.mkdir(exist_ok=True)
    docs, encode, vectors = index_inputs()
    index = defaultdict(list)
    for i, d in enumerate(docs):
        index[d["product_id"]].append(i)
    inputs = []
    group = data["validation"] + data["test"]
    queries = []
    for x in group:
        p = plans[x["id"]]
        if p["input"] != x["query"]:
            raise ValueError("Query mismatch")
        queries.extend([x["query"], *p["plan"]["facets"]])
    emb = encode(queries).reshape(len(group), 3, -1)
    coverage = []
    for x, e in zip(group, emb, strict=True):
        scores = []
        plan = plans[x["id"]]["plan"]
        for pid in x["top10"]["hybrid"]:
            ids = index[pid]
            sim = vectors[ids] @ e.T
            best = [docs[ids[j]]["text"] for j in sim.argmax(axis=0)]
            inputs.extend(
                [(plan["expand"], best[0]), *zip(plan["facets"], best[1:], strict=True)]
            )
            scores.append(float(sim[:, 1:].max(axis=0).min()))
        coverage.append(scores)
    print("Local cross-encoder pairs", len(inputs), flush=True)
    model = CrossEncoder(
        CROSS, revision=CROSS_REV, device="cpu", max_length=128, local_files_only=True
    )
    scores = model.predict(inputs, batch_size=64, show_progress_bar=False).reshape(
        len(group), 10, 3
    )
    output = []
    for x, c, s in zip(group, coverage, scores, strict=True):
        top = x["top10"]["hybrid"]
        variants = {
            "expanded_cross": s[:, 0],
            "facet_cross": s[:, 1:].mean(axis=1),
            "coverage": c,
        }
        output.append(
            {"id": x["id"], "top10": {k: reorder(top, v) for k, v in variants.items()}}
        )
    write(DEST / "reranked.jsonl", output)
    save(
        DEST / "rerank_meta.json",
        {
            "plans": run["plans"],
            "rankings": run["rankings"],
            "reranked": sha(DEST / "reranked.jsonl"),
        },
    )


if __name__ == "__main__":
    main()
