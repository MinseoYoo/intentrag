"""Paired, multi-category evidence retrieval and first-response evaluation."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from itertools import zip_longest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/golden_v1"))
from live import complete
from intentrag.search import BM25

ARMS = ("generic", "requirements")


def retrieve(index, queries, candidates, budget):
    hits = {}
    rankings = [index.rank(query, candidates=candidates) for query in queries]
    for group in zip_longest(*rankings):
        for row in group:
            if row is not None:
                hits[row["source_id"]] = row
                if len(hits) == budget:
                    return hits
    return hits


def query_pair(case, ask):
    if ask is None:
        pair = case["smoke_queries"]
    else:
        pair = json.loads(ask(
            "Generate two sets of English BM25 queries. Generic queries each "
            "represent the whole request. Requirements queries follow the given "
            "requirements in order, one query per requirement. Return a JSON "
            "object with generic and requirements arrays. Both arrays must have "
            "exactly one query per listed requirement.\n"
            + json.dumps({k: case[k] for k in ("request", "requirements")}, ensure_ascii=False)
        ))
    for arm in ARMS:
        queries = pair[arm]
        if not isinstance(queries, list) or len(queries) != len(case["requirements"]) or any(
            not isinstance(q, str) or not q.strip() for q in queries
        ):
            raise ValueError(f"Invalid {arm} queries for {case['id']}")
    return pair


def recover(case, source_ids):
    return {
        product for product, bundles in case["eligible"].items()
        if any(set(bundle) <= source_ids for bundle in bundles)
    }


def respond(case, evidence, ask):
    if ask is None:
        grounded = recover(case, evidence.keys())
        if grounded:
            product = sorted(grounded)[0]
            bundle = next(b for b in case["eligible"][product] if set(b) <= evidence.keys())
            return {"status": "ready", "first_group": [{"product_id": product, "source_ids": bundle}]}
        return {"status": "insufficient_evidence", "first_group": []}

    return json.loads(ask(
        "Answer using the supplied evidence only. Respect all required conditions "
        "and distinguish manufacturer documents, listings, and buyer reports. "
        "Return JSON with status (ready, no_match, insufficient_evidence, clarify) "
        "and first_group (an array of product_id and source_ids objects). Cite "
        "all evidence needed for each recommended product. Use an empty first_group "
        "for non-ready responses. Use no_match only when the supplied catalog evidence "
        "establishes that no candidate qualifies.\n"
        + json.dumps({
            "request": case["request"],
            "evidence": list(evidence.values()),
        }, ensure_ascii=False)
    ))


def score_response(case, answer, evidence):
    group = answer["first_group"]
    if answer["status"] != case["status"]:
        return False
    if case["status"] != "ready":
        return group == []
    return bool(group) and all(
        all(s in evidence and evidence[s]["product_id"] == item["product_id"] for s in item["source_ids"])
        and item["product_id"] in recover(case, set(item["source_ids"]))
        for item in group
    )


def validate(data, smoke):
    if data["kind"] != ("synthetic" if smoke else "reviewed"):
        raise ValueError("Use --smoke for the synthetic fixture. Live input must have reviewed labels.")
    docs = {d["source_id"]: d for d in data["documents"]}
    if len(docs) != len(data["documents"]):
        raise ValueError("Duplicate source IDs")
    ids = set()
    for case in data["cases"]:
        if case["id"] in ids or not case["requirements"] or not case["candidates"]:
            raise ValueError(f"Invalid case {case['id']}")
        ids.add(case["id"])
        catalog = {d["product_id"] for d in docs.values() if d["category"] == case["category"]}
        if not set(case["candidates"]) <= catalog:
            raise ValueError(f"Candidate outside category: {case['id']}")
        if case["status"] not in {"ready", "no_match", "insufficient_evidence", "clarify"}:
            raise ValueError(f"Invalid status: {case['id']}")
        if bool(case["eligible"]) != (case["status"] == "ready"):
            raise ValueError(f"Eligibility and status disagree: {case['id']}")
        for product, bundles in case["eligible"].items():
            if product not in case["candidates"] or not bundles:
                raise ValueError(f"Invalid eligible product: {product}")
            for bundle in bundles:
                if not bundle or any(
                    docs[s]["product_id"] != product or docs[s]["category"] != case["category"]
                    for s in bundle
                ):
                    raise ValueError(f"Misattributed evidence: {case['id']}")


def run(data, ask, budget, output):
    indexes = {}
    for category in {case["category"] for case in data["cases"]}:
        indexes[category] = BM25([
            {**d, "rid": d["source_id"]} for d in data["documents"]
            if d["category"] == category and d["source_type"] == "verified_review"
        ])
    totals = {}
    for case in data["cases"]:
        candidates = set(case["candidates"])
        pair = query_pair(case, ask)
        shared = {
            d["source_id"]: d for d in data["documents"]
            if d["source_type"] != "verified_review"
            and d["product_id"] in candidates and d["category"] == case["category"]
        }
        result = {k: case[k] for k in ("id", "category", "family", "variant", "status")}
        for arm in ARMS:
            hits = retrieve(indexes[case["category"]], pair[arm], candidates, budget)
            evidence = shared | hits
            answer = respond(case, evidence, ask)
            result[arm] = {
                "queries": pair[arm], "reviews": list(hits),
                "retrieved_complete": bool(recover(case, evidence.keys())),
                "answer": answer, "response_pass": score_response(case, answer, evidence),
            }
        counts = totals.setdefault((case["category"], case["status"]), Counter())
        counts["requests"] += 1
        for metric in ("retrieved_complete", "response_pass"):
            generic, intent = (result[arm][metric] for arm in ARMS)
            counts[f"{metric}_generic"] += generic
            counts[f"{metric}_requirements"] += intent
            outcome = "win" if intent > generic else "loss" if intent < generic else "tie"
            counts[f"{metric}_{outcome}"] += 1
        print(json.dumps(result, ensure_ascii=False), file=output, flush=True)
    return [
        {"category": category, "status": status, **counts}
        for (category, status), counts in sorted(totals.items())
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--budget", type=int, default=12)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.budget < 1:
        parser.error("--budget must be positive")
    raw = args.dataset.read_bytes()
    data = json.loads(raw)
    validate(data, args.smoke)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        print(json.dumps({"dataset_sha256": hashlib.sha256(raw).hexdigest(),
                          "kind": data["kind"], "review_budget": args.budget}), file=output)
        summary = run(data, complete if args.live else None, args.budget, output)
        print(json.dumps({"summary": summary}), file=output)


if __name__ == "__main__":
    main()
