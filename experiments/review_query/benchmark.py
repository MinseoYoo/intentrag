"""Full-catalog top document per product; RRF at the product level."""

import json
import sys
from time import perf_counter

import numpy as np
from sentence_transformers import CrossEncoder, SentenceTransformer

from intentrag.search import BM25

from .build import ROOT, rows, save, sha, write
from .metrics import fuse, metrics

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REV = "c9745ed1d9f207416be6d2e6f8de32d1f16199bf"


CROSS = "cross-encoder/ms-marco-MiniLM-L-6-v2"
CROSS_REV = "233902d25c440f23af6f7d6e94d2946bac0bee0a"


def index_inputs(root=ROOT):
    import torch

    torch.set_num_threads(4)
    docs = [
        {
            "product_id": p["product_id"],
            "rid": "listing:" + p["product_id"],
            "text": p["title"]
            + " "
            + json.dumps([p["features"], p["description"]], ensure_ascii=False),
        }
        for p in rows(root / "products.jsonl")
    ]
    docs.extend(
        {"rid": r["source_id"], "product_id": r["product_id"], "text": r["text"]}
        for r in rows(root / "retrieval_reviews.jsonl")
    )
    model = SentenceTransformer(MODEL, revision=REV, device="cpu")

    def encode(texts):
        return model.encode(
            texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False
        )

    import hashlib

    key = hashlib.sha256((MODEL + REV + json.dumps(docs)).encode()).hexdigest()
    cache = root / (key + ".npy")
    if not cache.exists():
        print("Embedding", len(docs), flush=True)
        vectors = encode([d["text"] for d in docs])
        np.save(cache, vectors)
    return docs, encode, np.load(cache)


def main():
    docs, encode, vectors = index_inputs()
    if "--index" in sys.argv:
        return
    from .validate import verify

    verify()
    qs = rows(ROOT / "queries.jsonl")
    index = BM25(docs)
    t = perf_counter()
    embeddings = encode([q["query"] for q in qs])
    embed_s = perf_counter() - t
    results = []
    groups = {}
    batch = []
    inputs = []
    for q, v in zip(qs, embeddings, strict=True):
        start = perf_counter()
        a = list(dict.fromkeys(d["product_id"] for d in index.rank(q["query"])))
        mid = perf_counter()
        best = {}
        for i in np.argsort(-(vectors @ v), kind="stable"):
            best.setdefault(docs[i]["product_id"], docs[i]["text"])
        b = list(best)
        end = perf_counter()
        orders = {"bm25": a, "dense": b, "hybrid": fuse(a, b)}
        batch.append((q, orders, mid - start, end - mid))
        inputs.extend((q["query"], best[pid]) for pid in orders["hybrid"][:10])
    print("Reranking", len(inputs), flush=True)
    reranker = CrossEncoder(CROSS, revision=CROSS_REV, device="cpu", max_length=128)
    started = perf_counter()
    scores = reranker.predict(inputs, batch_size=64, show_progress_bar=False).reshape(
        len(qs), 10
    )
    rerank_s = perf_counter() - started
    for (q, orders, bm_time, dense_time), scores_row in zip(batch, scores, strict=True):
        h = orders["hybrid"]
        orders["cross"] = [h[i] for i in np.argsort(-scores_row, kind="stable")] + h[
            10:
        ]
        target = q["target_product_id"]
        ranks = {
            method: order.index(target) + 1 if target in order else 0
            for method, order in orders.items()
        }
        results.append(
            {
                "id": q["query_id"],
                "ranks": ranks,
                "top10": {k: v[:10] for k, v in orders.items()},
                "bm25_s": bm_time,
                "dense_search_s": dense_time,
            }
        )
        for name in ("overall", q["query_type"], q["category"]):
            groups.setdefault(q["split"] + "/" + name, []).append(ranks)
    summary = {
        name: {"n": len(group), **{k: metrics([r[k] for r in group]) for k in group[0]}}
        for name, group in groups.items()
    }
    write(ROOT / "rankings.jsonl", results)
    save(
        ROOT / "scores.json",
        {
            "model": MODEL,
            "revision": REV,
            "cross": CROSS,
            "cross_revision": CROSS_REV,
            "rerank_s": rerank_s,
            "queries_hash": sha(ROOT / "queries.jsonl"),
            "embedding_s": embed_s,
            "groups": summary,
        },
    )
    print(summary["test/overall"])


if __name__ == "__main__":
    main()
