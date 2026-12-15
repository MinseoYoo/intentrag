"""Compare sparse, local dense and reciprocal rank fusion on the same review IDs."""

import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from pilot.sony.audit import rows
from pilot.sony.extract import MODELS

from .evidence_search import BM25, QUERIES, evaluate

REVISION = "c9745ed1d9f207416be6d2e6f8de32d1f16199bf"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def fuse(*rankings):
    scores = defaultdict(float)
    docs = {}
    for ranking in rankings:
        for rank, row in enumerate(ranking, 1):
            scores[row["rid"]] += 1 / (60 + rank)
            docs[row["rid"]] = row
    return [docs[key] for key in sorted(scores, key=lambda key: (-scores[key], key))]


def dense_rankings(reviews):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(4)
    encoder = SentenceTransformer(
        MODEL, revision=REVISION, local_files_only=True, device="cpu"
    )
    encoder.eval()
    tokenized = encoder.tokenizer(
        [r["text"] for r in reviews],
        truncation=True,
        max_length=256,
        stride=32,
        return_overflowing_tokens=True,
    )
    owners = tokenized.pop("overflow_to_sample_mapping")
    order = sorted(range(len(owners)), key=lambda i: len(tokenized["input_ids"][i]))
    queries = encoder.encode(
        list(QUERIES.values()), normalize_embeddings=True, convert_to_tensor=True
    )
    best = torch.full((len(reviews), len(queries)), -float("inf"))
    with torch.inference_mode():
        for start in range(0, len(order), 32):
            indices = order[start : start + 32]
            batch = encoder.tokenizer.pad(
                [{k: v[i] for k, v in tokenized.items()} for i in indices],
                return_tensors="pt",
            )
            vec = encoder(dict(batch))["sentence_embedding"]
            sims = torch.nn.functional.normalize(vec, dim=1) @ queries.T
            for i, score in zip(indices, sims, strict=True):
                j = owners[i]
                best[j] = torch.maximum(best[j], score)
    if not torch.isfinite(best).all():
        raise ValueError("missing embeddings")
    ranked = {}
    for aspect, scores in zip(QUERIES, best.T.tolist(), strict=True):
        ranked[aspect] = [
            reviews[i]
            for i in sorted(
                range(len(reviews)), key=lambda i: (-scores[i], reviews[i]["rid"])
            )
        ]
    return ranked, len(owners)


def methods(reviews):
    sparse = BM25(reviews, stem=True)
    dense, chunks = dense_rankings(reviews)
    extra = defaultdict(dict)
    for a, q in QUERIES.items():
        sparse_rows = sparse.rank(q)
        for m in MODELS:
            for scope in ("global", "filtered"):

                def subset(ranking, scope=scope, m=m):
                    return [r for r in ranking if scope == "global" or r["model"] == m]

                s, d = subset(sparse_rows), subset(dense[a])
                for name, ranking in [("stem", s), ("dense", d), ("rrf", fuse(s, d))]:
                    extra[name + "_" + scope][a, m] = ranking
    return extra, chunks


def run(path, out):
    if out.exists():
        raise FileExistsError(out)
    data = rows(path)
    rankings, chunks = methods(data)
    examples = Path(__file__).resolve().parents[1] / "pilot/sony/aspect_examples.csv"
    with examples.open() as f:
        report = evaluate(data, csv.DictReader(f), rankings)
    report["sha256"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (path, examples)
    }
    report["encoder"] = {
        "model": MODEL,
        "revision": REVISION,
        "chunks": chunks,
        "window": 256,
        "overlap": 32,
        "pooling": "max cosine",
        "rrf_k": 60,
    }
    with out.open("x") as f:
        json.dump(report, f, indent=2)
    for name, v in report["runs"].items():
        print(name, v["metrics"])


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
