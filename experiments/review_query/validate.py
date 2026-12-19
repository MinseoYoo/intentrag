"""Check provenance, chronology, ID and text leakage before scoring."""

import json
from collections import Counter, defaultdict

from .build import ROOT, grams, near, norm, rows, save, sha
from .generate import TYPES, validate


def check(ok, why):
    if not ok:
        raise ValueError(why)


def verify_sources(root=ROOT):
    manifest = json.loads((root / "manifest.json").read_text())
    for file, h in manifest["files"].items():
        check(sha(root / file) == h, file + " changed")
    prods = rows(root / "products.jsonl")
    products = {p["product_id"]: p for p in prods}
    check(len(products) == len(prods) == 100, "Product IDs")
    reviews = rows(root / "retrieval_reviews.jsonl")
    generation = rows(root / "generation_reviews.jsonl")
    check(
        len({r["source_id"] for r in reviews + generation})
        == len(reviews) + len(generation),
        "Review ID overlap",
    )
    check(
        all(r["verified_purchase"] is True for r in reviews + generation),
        "Unverified review",
    )
    check(
        len({norm(r["text"]) for r in reviews + generation})
        == len(reviews) + len(generation),
        "Duplicate review",
    )
    for pid in products:
        early = [r["timestamp"] for r in reviews if r["product_id"] == pid]
        late = [r["timestamp"] for r in generation if r["product_id"] == pid]
        check(
            len(early) == 40 and len(late) == 2 and max(early) < min(late),
            "Review count or chronology",
        )
    inverted = defaultdict(set)
    for i, r in enumerate(reviews):
        for g in grams(r["text"], 4):
            inverted[g].add(i)
    for r in generation:
        g = grams(r["text"], 4)
        for i in set().union(*(inverted[h] for h in g)):
            check(
                not near(g, grams(reviews[i]["text"], 4)),
                "Near-duplicate source " + r["source_id"],
            )
    return products, generation

def verify():
    products,generation=verify_sources()
    by_id = {r["source_id"]: r for r in generation}
    queries = rows(ROOT / "queries.jsonl")
    families = defaultdict(dict)
    duplicates = defaultdict(list)
    for q in queries:
        rid = q["source_review_id"]
        r = by_id[rid]
        p = products[r["product_id"]]
        k = q["query_type"]
        check(
            q["target_product_id"] == p["product_id"]
            and q["category"] == p["category"]
            and q["split"] == p["split"]
            and q["family_id"] == rid
            and k in TYPES
            and q["query_id"] == rid + "-" + k,
            "Invalid query mapping",
        )
        check(k not in families[rid], "Duplicate variant")
        families[rid][k] = q["query"]
        families[rid]["evidence"] = q["evidence"]
        duplicates[norm(q["query"])].append(q["query_id"])
    check(len(families) == 200 and len(queries) == 1000, "Incomplete benchmark")
    for rid, v in families.items():
        validate(v, by_id[rid], products[by_id[rid]["product_id"]])
    repeated = [v for v in duplicates.values() if len(v) > 1]
    result = {
        "queries": len(queries),
        "families": len(families),
        "splits": Counter(q["split"] for q in queries),
        "duplicate_groups": repeated,
        "query_hash": sha(ROOT / "queries.jsonl"),
    }
    save(ROOT / "quality.json", result)
    print(result)
    check(not repeated, "Repeated queries; regenerate duplicates")


if __name__ == "__main__":
    verify()
