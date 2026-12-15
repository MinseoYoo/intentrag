"""Exact sensitivity analysis over all catalog orders on the tiny fixture."""

import json
import sys
from collections import Counter
from itertools import permutations
from pathlib import Path

from experiments.routes import Engine, grade


def measure(data):
    products = data["products"]
    if len(products) > 7:
        raise ValueError("Only for the tiny fixture")
    engine = Engine(products)
    results = []
    for split, family, kind, q, gold in data["queries"]:
        if split != "test" or kind != "dependent":
            continue
        args = engine.parse(q)
        eligible = {
            p
            for p, price, f, _ in products
            if (args["cap"] is None or price <= args["cap"])
            and (args["feature"] is None or f == args["feature"])
        }
        if len(eligible) != args["count"]:
            raise ValueError("ambiguous gold under permutation")
        changes = Counter()
        for order in permutations(products):
            engine.products = order
            normal = grade(engine.run(q, "intent"), gold)
            blocked = grade(engine.run(q, "intent", True, normal["route"]), gold)
            changes[(normal["success"], blocked["success"])] += 1
        results.append(
            {
                "family": family,
                "query": q,
                "orders": sum(changes.values()),
                "improved": changes[1, 0],
                "lost": changes[0, 1],
                "both_ok": changes[1, 1],
                "both_failed": changes[0, 0],
            }
        )
    return results


if __name__ == "__main__":
    print(
        json.dumps(
            measure(json.loads(Path(sys.argv[1]).read_text())),
            ensure_ascii=False,
            indent=2,
        )
    )
