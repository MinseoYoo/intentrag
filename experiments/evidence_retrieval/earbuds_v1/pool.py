"""Blind, paired evidence judging for the joint experience split."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from random import Random

from build import DATA, LABEL, read, sha, write

ARMS = ("whole", "multi", "requirements")
RELATIONS = {"supports", "contradicts", "related", "irrelevant"}


def indexed(path, key):
    rows = {}
    for row in read(path):
        if row[key] in rows:
            raise ValueError(f"Duplicate {key} in {path}")
        rows[row[key]] = row
    return rows


def prepare(run, out):
    labels = indexed(LABEL / "joint/labels.jsonl", "qid")
    questions = indexed(LABEL / "joint/queries.jsonl", "qid")
    docs = indexed(DATA / "reviews.jsonl", "source_id")
    results = indexed(run, "qid")
    if results.keys() != labels.keys() or labels.keys() != questions.keys():
        raise ValueError("Joint request IDs differ")
    items, mapping = [], []
    for qid, row in results.items():
        known = {w["source_id"] for w in labels[qid]["review_witnesses"]}
        retrieved = {arm: row[arm]["reviews"] for arm in ARMS}
        for hits in retrieved.values():
            if any(docs[s]["product_id"] != p for s, p in hits.items()):
                raise ValueError("Wrong review attribution")
        for source in sorted(known.union(*retrieved.values())):
            doc = docs[source]
            item_id = hashlib.sha256(f"{qid}|{source}".encode()).hexdigest()[:20]
            mapping.append(
                {
                    "item_id": item_id,
                    "qid": qid,
                    "product": doc["product_id"],
                    "source": source,
                    "arms": [a for a in ARMS if source in retrieved[a]],
                }
            )
            items.append(
                {
                    "item_id": item_id,
                    "request": questions[qid]["query"],
                    "requirements": labels[qid]["must"],
                    "text": doc["text"],
                    "judgments": {c: None for c in labels[qid]["must"]},
                }
            )
    Random(20261217).shuffle(items)
    out.mkdir(parents=True, exist_ok=False)
    write(out / "blind.jsonl", items)
    write(out / "key.jsonl", mapping)
    manifest = {p: sha(out / p) for p in ("blind.jsonl", "key.jsonl")}
    manifest["run_sha256"] = sha(run)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"{len(results)} requests, {len(items)} pooled request-review pairs")


def validated(row, item):
    values = row["judgments"]
    if values.keys() != item["requirements"].keys():
        raise ValueError(f"Condition mismatch: {item['item_id']}")
    for value in values.values():
        if not isinstance(value, dict) or value.get("relation") not in RELATIONS:
            raise ValueError(f"Incomplete judgment: {item['item_id']}")
        if value["relation"] in {"supports", "contradicts"}:
            quote = value.get("quote")
            if (
                not isinstance(quote, str)
                or not quote.strip()
                or quote not in item["text"]
            ):
                raise ValueError(f"Missing verbatim evidence: {item['item_id']}")
    return {k: v["relation"] for k, v in values.items()}


def score(pool, first, second, adjudicated=None):
    manifest = json.loads((pool / "manifest.json").read_text())
    for name in ("blind.jsonl", "key.jsonl"):
        if sha(pool / name) != manifest[name]:
            raise ValueError("Pool snapshot changed")
    items = indexed(pool / "blind.jsonl", "item_id")
    key = indexed(pool / "key.jsonl", "item_id")
    if first.resolve() == second.resolve():
        raise ValueError("Provide separate independent judgments")
    a, b = (indexed(p, "item_id") for p in (first, second))
    decisions = indexed(adjudicated, "item_id") if adjudicated else {}
    if (
        not (a.keys() == b.keys() == items.keys() == key.keys())
        or decisions.keys() - items.keys()
    ):
        raise ValueError("Judgment coverage mismatch")
    unresolved = []
    coverage = defaultdict(set)
    must = {}
    agreements = Counter()
    for i, item in items.items():
        left, right = validated(a[i], item), validated(b[i], item)
        meta = key[i]
        must[meta["qid"]] = set(left)
        for c in left:
            agreements["total"] += 1
            agreements["agreed"] += left[c] == right[c]
        if left != right:
            if i not in decisions:
                unresolved.append(i)
                continue
            resolved = validated(decisions[i], item)
        else:
            resolved = left
        for arm in meta["arms"]:
            coverage[arm, meta["qid"], meta["product"]].update(
                c for c, v in resolved.items() if v == "supports"
            )
    if unresolved:
        return {"agreement": dict(agreements), "needs_adjudication": unresolved}
    hits = {
        arm: [
            q
            for q, criteria in must.items()
            if any(
                criteria <= found
                for (a, qid, _), found in coverage.items()
                if a == arm and qid == q
            )
        ]
        for arm in ARMS
    }
    return {
        "agreement": dict(agreements),
        "requests": len(must),
        "sufficient_qids": hits,
        "counts": {a: len(qs) for a, qs in hits.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    export = sub.add_parser("prepare")
    export.add_argument("run", type=Path)
    export.add_argument("out", type=Path)
    evaluate = sub.add_parser("score")
    for arg in ("pool", "first", "second"):
        evaluate.add_argument(arg, type=Path)
    evaluate.add_argument("--adjudicated", type=Path)
    args = parser.parse_args()
    if args.cmd == "prepare":
        prepare(args.run, args.out)
    else:
        print(
            json.dumps(
                score(args.pool, args.first, args.second, args.adjudicated), indent=2
            )
        )
