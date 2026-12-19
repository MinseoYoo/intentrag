"""Local retrieval confidence, independent of targets and intent plans."""

import math

import numpy as np

from intentrag.search import BM25, tokens

from .benchmark import index_inputs
from .plans import ROOT, rows, save, sha
from .rerank import DEST
from .router import load_data


def spread(values):
    x = np.asarray(values[:10], dtype=float)
    if not len(x):
        return [0.0] * 5
    p = np.exp((x - x.max()) / (x.std() + 1e-8))
    p /= p.sum()
    return [
        x[0],
        x[0] - x[min(1, len(x) - 1)],
        x[0] - x[-1],
        x.mean(),
        -float(p @ np.log(p)),
    ]


def agreement(a, b):
    return [len(set(a[:k]) & set(b[:k])) / k for k in (1, 3, 5, 10)] + [
        sum(
            1 / (i + 1) / (b.index(pid) + 1)
            for i, pid in enumerate(a[:10])
            if pid in b[:10]
        )
    ]


def main():
    data, _ = load_data()
    group = [row for split in data.values() for row in split]
    docs, encode, vectors = index_inputs()
    bm = BM25(docs)
    cats = {p["product_id"]: p["category"] for p in rows(ROOT / "products.jsonl")}
    features = []
    emb = encode([x["query"] for x in group])
    for x, v in zip(group, emb, strict=True):
        terms = set(tokens(x["query"]))
        idfs = {
            t: math.log(1 + (len(docs) - bm.df[t] + 0.5) / (bm.df[t] + 0.5))
            for t in terms
        }
        lexical = {}
        for d, counts, n in bm.docs:
            norm = bm.k1 * (1 - bm.b + bm.b * n / bm.avg)
            score = sum(
                idfs[t] * counts[t] * (bm.k1 + 1) / (counts[t] + norm)
                for t in terms
                if counts[t]
            )
            if score:
                lexical[d["product_id"]] = max(score, lexical.get(d["product_id"], 0))
        dense = {}
        for d, score in zip(docs, vectors @ v, strict=True):
            pid = d["product_id"]
            dense[pid] = max(score, dense.get(pid, -2))
        a = x["top10"]["bm25"]
        b = x["top10"]["dense"]
        if not a or not b:
            raise ValueError("No initial ranking")
        if not all(
            np.allclose(
                [scores[p] for p in ids],
                sorted(scores.values(), reverse=True)[: len(ids)],
                atol=1e-5,
            )
            for ids, scores in [(a, lexical), (b, dense)]
        ):
            raise ValueError("Scores disagree with frozen ranking")
        extra = [
            len(terms),
            np.mean(list(idfs.values())),
            max(idfs.values()),
            len(lexical),
        ]
        for ids in (a, b):
            extra.append(sum(cats[p] == cats[ids[0]] for p in ids) / len(ids))
        features.append(
            spread(sorted(lexical.values(), reverse=True))
            + spread(sorted(dense.values(), reverse=True))
            + agreement(a, b)
            + extra
        )
    DEST.mkdir(exist_ok=True)
    np.savez(
        DEST / "features.npz",
        ids=[x["id"] for x in group],
        embedding=emb,
        retrieval=features,
    )
    save(
        DEST / "features.json",
        {"features": sha(DEST / "features.npz"), "source": sha(ROOT / "queries.jsonl")},
    )


if __name__ == "__main__":
    main()
