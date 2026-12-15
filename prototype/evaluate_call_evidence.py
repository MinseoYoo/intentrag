"""Compare request interpretation and evidence policy with controlled call fixtures."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .call_evidence import CALL_PERFORMANCE
from .context_parser import understand_context
from .first_response import DATA, VOICE, Request, read_rows, respond, understand

CASES = Path(__file__).resolve().parent / "evaluation"
WIND_WALK = ("wind", "walking")
LINKBUDS = "sony.wf-ls900n"
C500 = "sony.wf-c500"


def observation(source_id, product_id, direction, conditions, outcome="supports"):
    return {
        "source_id": "fixture." + source_id,
        "source_type": "independent_call_test",
        "product_id": product_id,
        "url": None,
        "facts": {CALL_PERFORMANCE: {
            "direction": direction, "conditions": conditions, "outcome": outcome,
            "summary": "실험용 가상 관찰",
        }},
    }


FIXTURES = {
    "original": [],
    "support": [observation("linkbuds.send.wind_walk", LINKBUDS, "send", WIND_WALK)],
    "wrong_environment": [observation("linkbuds.send.wind", LINKBUDS, "send", ("wind",))],
    "wrong_direction": [observation("linkbuds.receive.wind_walk", LINKBUDS, "receive", WIND_WALK)],
    "receive_support": [observation("c500.receive.subway", C500, "receive", ("subway",))],
}
FIXTURES["conflicting"] = FIXTURES["support"] + [
    observation("linkbuds.send.wind_walk_negative", LINKBUDS, "send", WIND_WALK, "contradicts"),
]


def compare(case, directory):
    message = case["message"]
    gold = Request(
        scope=tuple(case.get("scope", [])), sections=("recommendations",), conditions={},
        topics=(VOICE,), purpose=case["direction"],
        environment=", ".join(case["conditions"]), usage_conditions=tuple(case["conditions"]),
    )
    rows = {}
    for name, request in (
        ("rules", understand(message)), ("context", understand_context(message)), ("gold", gold)
    ):
        interpreted = (
            not request.issue and request.purpose == gold.purpose and request.scope == gold.scope
            and set(request.usage_conditions) == set(gold.usage_conditions)
            and "recommendations" in request.sections
        )
        for policy, match_context in (("general", False), ("scoped", True)):
            answer = respond(request, directory, match_call_context=match_context)
            cards = answer["sections"].get("recommendations", [])
            alternatives = answer["sections"].get("alternatives", [])
            recommended = sorted(card["product_id"] for card in cards)
            source_ids = sorted({e["source_id"] for card in cards for e in card["evidence"]})
            in_scope = not gold.scope or all(card["product_id"] in gold.scope for card in cards + alternatives)
            approved_source = case.get("required_source")
            passed = (
                answer["status"] == case["status"] and recommended == sorted(case["recommended"])
                and in_scope and (approved_source is None or approved_source in source_ids)
            )
            rows[f"{name}.{policy}"] = {
                "interpretation_pass": interpreted, "response_pass": passed,
                "joint_pass": interpreted and passed, "status": answer["status"],
                "recommended": recommended, "source_ids": source_ids,
                "alternatives": [card["product_id"] for card in alternatives],
            }
    return rows


def main():
    cases = read_rows(CASES, "call_cases.jsonl")
    official = read_rows(DATA, "official_facts.jsonl")
    results = {}
    with TemporaryDirectory() as folder:
        directory = Path(folder)
        for name in ("products.jsonl", "review_evidence_refs.jsonl"):
            (directory / name).symlink_to(DATA / name)
        for case in cases:
            rows = official + FIXTURES[case["state"]]
            (directory / "official_facts.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
            )
            results[case["id"]] = compare(case, directory)
    metrics = ("interpretation_pass", "response_pass", "joint_pass")
    summary = {
        arm: {key: sum(row[arm][key] for row in results.values()) for key in metrics}
        for arm in next(iter(results.values()))
    }
    print(json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
