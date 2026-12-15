"""Post-hoc replay of actual saved plans and findings, with unchanged benchmark grading."""

import json

from intentrag.revised import RevisedDiscovery

from .discovery_comparison import grade, save
from .discovery_pilot import CASES, ROOT


def main():
    source = ROOT / "runs/revised-initial16-paired"
    output = ROOT / "runs/revised-initial16-fixed-replay"
    output.mkdir(exist_ok=True)
    calls = [
        json.loads(p.read_text()) for p in sorted((source / "calls").glob("*.json"))
    ]
    records = []
    for cid, family, query in json.loads(CASES.read_text()):
        original = json.loads((source / (cid + ".json")).read_text())
        plan = original["revised"]["state"]["interpretation"]
        matching = []
        for call in calls:
            request = json.loads(call["prompt"])
            if (
                request["output_schema"]["title"] == "Findings"
                and request["inputs"][0] == plan["goals"][0]
            ):
                matching.append(call["response"])

        def complete(prompt, matching=matching):
            request = json.loads(prompt)
            if request["output_schema"]["title"] != "Findings" or len(matching) != 1:
                raise RuntimeError("Missing or ambiguous saved model response")
            return matching[0]

        engine = RevisedDiscovery(ROOT, complete)
        state = {"query": query, "method": "intentrag", "interpretation": plan}
        try:
            state.update(engine.retrieve(state))
            state.update(engine.recommend(state))
            result = {"state": state, "passed": grade(state, family)["passed"]}
        except (ValueError, RuntimeError) as error:
            result = {"state": state, "passed": False, "error": str(error)}
        row = {
            "id": cid,
            "before": original["revised"]["passed"],
            "after": result,
            "baseline_fresh": original["baseline_fresh"]["passed"],
        }
        records.append(row)
        print(cid, row["before"], result["passed"], result.get("error", ""))
    summary = {
        "before": sum(r["before"] for r in records),
        "after": sum(r["after"]["passed"] for r in records),
        "baseline_fresh": sum(r["baseline_fresh"] for r in records),
        "total": len(records),
        "scope": "Post-hoc development replay; saved LLM plans and findings, updated execution; unchanged grader",
    }
    save(output / "results.json", {"summary": summary, "records": records})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
