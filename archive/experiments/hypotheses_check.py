"""Replay the archived planning responses and isolate post-hoc quota effects."""

import json
from pathlib import Path

from experiments.hypotheses import cases, freeze
from experiments.sony_mixed import evaluate
from experiments.sony_routes import prepare


def check(report, source):
    engine, gold, previous = prepare(source)
    if json.loads(json.dumps(freeze(engine, previous))) != report["design"]:
        raise ValueError("design mismatch")
    output = []
    for i, (case, row) in enumerate(zip(cases(), report["results"], strict=True)):
        if row["prompt_sha256"] != report["design"]["prompts"][i]:
            raise ValueError("prompt mismatch")
        p = row["plan"]
        replay = evaluate(engine, case, {"raw": json.dumps(p)})
        for method, run in replay["runs"].items():
            if any(row["runs"][method][k] != v for k, v in run.items()):
                raise ValueError((i, method))
        if not case[2] or case[3]:
            continue
        route = row["runs"]["intent"]["route"]
        trace = engine.run(route, row["ids"], p["rule"], p["aspect"], balanced=True)
        docs = next(t["docs"] for t in trace if t["source"] == "review")
        output.append(
            {
                "case": i,
                "models": sorted({m for _, m, _ in docs}),
                "lines": [line for _, _, line in docs],
                "hits": sum((case[2], m, line) in gold for _, m, line in docs),
            }
        )
    return output


if __name__ == "__main__":
    report = json.loads(Path("archive/experiments/results/hypotheses-v1.json").read_text())
    print(json.dumps(check(report, Path("runs/full/reviews.jsonl")), indent=2))
