"""Compare first responses with shared plans and different review search queries."""

import argparse
import copy
import hashlib
import json
from collections import Counter

from bench import D, ROOT, complete, judge, records


def run_pair(engine, question):
    state = {"query": question, "method": "intentrag"}
    state.update(engine.interpret(state))
    generic = copy.deepcopy(state)
    plan = generic["interpretation"]
    experience = [
        r for goal in plan["goals"] for r in goal["requirements"]
        if r["attribute"] == "experience"
    ]
    if experience and not (plan["clarification"] and plan["clarification_role"] == "must"):
        prompt = (
            "Rewrite the whole purchase request as general English review search "
            "queries. Each query should represent the whole request. Return a JSON "
            'object with a "queries" array of nonempty English strings.\n'
            + json.dumps({"request": question, "count": len(experience)}, ensure_ascii=False)
        )
        queries = json.loads(engine.complete(prompt))["queries"]
        if not isinstance(queries, list) or len(queries) != len(experience) or any(
            not isinstance(q, str) or not q.strip() for q in queries
        ):
            raise ValueError("General rewrite returned an invalid query list")
        for criterion, query in zip(experience, queries):
            criterion["search"] = query
    results = {}
    for name, arm in (("generic", generic), ("requirements", state)):
        arm.update(engine.retrieve(arm))
        arm.update(engine.recommend(arm))
        results[name] = arm
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "final"], default="dev")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    for name, digest in json.loads((D / "lock.json").read_text()).items():
        if hashlib.sha256((D / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Evaluation snapshot changed: {name}")
    cases = records(D / f"{args.split}-requests.jsonl")
    labels = records(D / f"{args.split}-labels.jsonl")
    if cases.keys() != labels.keys():
        raise ValueError("Mismatched requests and labels")
    if not args.run:
        print(f"{args.split}: {len(cases)} frozen Sony cases validated")
        return
    from intentrag import ProductDiscovery

    engine = ProductDiscovery(ROOT, complete)
    outcomes = Counter()
    for key, case in cases.items():
        results = run_pair(engine, case["question"])
        failures = {
            name: judge(labels[key], result["answers"])
            for name, result in results.items()
        }
        generic, requirements = (not failures[name] for name in ("generic", "requirements"))
        outcomes["wins" if requirements > generic else "losses" if generic > requirements else "ties"] += 1
        print(json.dumps({"id": key, "failures": failures, "results": results}, ensure_ascii=False), flush=True)
    print(json.dumps({"requests": len(cases), "paired_outcomes": outcomes}))


if __name__ == "__main__":
    main()
