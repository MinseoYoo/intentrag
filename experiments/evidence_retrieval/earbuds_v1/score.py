"""Score known evidence recovery, not exhaustive recommendation accuracy."""

import sys
from collections import Counter

from build import DATA, LABEL, read, sha


def check():
    for line in (LABEL / "checksums.txt").read_text().splitlines():
        expected, path = line.split()
        from pathlib import Path

        assert sha(Path(path)) == expected, path
    docs = {
        x["source_id"]: x
        for name in ["listings", "reviews"]
        for x in read(DATA / (name + ".jsonl"))
    }
    assert len(docs) == 33625
    seen = set()
    dev = set()
    for split, n in [("dev", 45), ("test", 105), ("joint", 12)]:
        queries = {x["qid"]: x["query"] for x in read(LABEL / split / "queries.jsonl")}
        labels = list(read(LABEL / split / "labels.jsonl"))
        assert len(queries) == len(labels) == len({x["qid"] for x in labels}) == n
        assert not seen.intersection(queries)
        seen.update(queries)
        for x in labels:
            q = queries[x["qid"]]
            assert all(
                p["product_id"] not in q
                for p in docs.values()
                if p["source_type"] == "listing"
            )
            ws = x["review_witnesses"] if split == "joint" else [x["review_witness"]]
            for w in ws:
                a, b = w["span"]
                r = docs[w["source_id"]]
                assert r["product_id"] == w["product_id"] and r["text"][a:b].strip()
                if split == "dev":
                    dev.add(w["source_id"])
                else:
                    assert w["source_id"] not in dev
            if split != "joint":
                assert len(x["judgments"]) == 32
                assert all(v in q for v in x["must"].values())
                feasible = [
                    p
                    for p in docs.values()
                    if p["source_type"] == "listing"
                    and all(p[k] == x["must"][k] for k in ("ip", "bluetooth"))
                ]
                assert (not feasible) == (x["status"] == "no_match")
                assert ("official" in x["must"]) == (
                    x["status"] == "insufficient_evidence"
                )
            assert bool(x["sufficient_sets"]) == (x["status"] == "eligible")
            for group in x["sufficient_sets"]:
                assert {docs[i]["product_id"] for i in group} == {ws[0]["product_id"]}
                if split != "joint":
                    assert docs[group[0]] in feasible
        print(split, dict(Counter(x["status"] for x in labels)))
    return docs


def score(split, predictions, budget=12):
    labels = {x["qid"]: x for x in read(LABEL / split / "labels.jsonl")}
    docs = {
        x["source_id"]
        for name in ["listings", "reviews"]
        for x in read(DATA / (name + ".jsonl"))
    }
    counts = Counter()
    for pred in predictions:
        x = labels.pop(pred["qid"])
        ids = pred["source_ids"]
        if (
            len(ids) != len(set(ids))
            or not set(ids) <= docs
            or sum(i.startswith("review:") for i in ids) > budget
        ):
            raise ValueError(pred["qid"])
        status = x["status"]
        counts[status] += 1
        counts[status + "_correct"] += pred["status"] == status
        if status == "eligible":
            counts["reference_recovered"] += any(
                set(g) <= set(ids) for g in x["sufficient_sets"]
            )
    if labels:
        raise ValueError("Missing predictions")
    return dict(counts)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        check()
        for split in ("dev", "test", "joint"):
            rows = [
                {
                    "qid": x["qid"],
                    "status": x["status"],
                    "source_ids": (x["sufficient_sets"] or [[]])[0],
                }
                for x in read(LABEL / split / "labels.jsonl")
            ]
            result = score(split, rows)
            assert result["reference_recovered"] == result["eligible"]
            for x in rows:
                x["source_ids"] = x["source_ids"][:-1]
            assert score(split, rows)["reference_recovered"] == 0
    else:
        print(score(sys.argv[1], read(sys.argv[2])))
