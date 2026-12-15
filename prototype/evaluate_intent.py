"""Compare the two parsers against the frozen product response examples."""

import json
from collections import Counter
from pathlib import Path

from .context_parser import understand_context
from .first_response import first_response, read_rows, understand

CASES = Path(__file__).resolve().parent / "evaluation"


def evaluate(case, parser):
    message = case["message"]
    request = parser(message)
    response = first_response(message, parser=parser)
    sections = response["sections"]
    failures = []

    expects_rewrite = case["status"] == "needs_new_request"
    if bool(request.issue) != expects_rewrite:
        failures.append("request_resolution")
    for key, observed in (
        ("purpose", request.purpose),
        ("environment", request.environment),
        ("topic", request.topics),
        ("condition", request.conditions),
        ("section", request.sections),
    ):
        if key in case and case[key] not in (observed if key != "purpose" else (observed,)):
            failures.append(key)
    interpretation_ok = not failures
    if response["status"] != case["status"]:
        failures.append("status")
    if "section" in case:
        section = case["section"]
        products = {card["product_id"] for card in sections.get(section, [])}
        if section not in sections or products != set(case["products"]):
            failures.append("product_set")
    if any(word not in response["headline"] for word in case.get("headline_has", [])):
        failures.append("rewrite_guidance")
    evidence = [e for cards in sections.values() for card in cards for e in card["evidence"]]
    if "evidence_type" in case and not any(
        item["source_type"] == case["evidence_type"] for item in evidence
    ):
        failures.append("evidence_type")
    if case.get("purpose") == "receive" and any(
        item["topic"] == "voice_pickup" for item in evidence
    ):
        failures.append("wrong_direction_evidence")
    return {"interpretation_pass": interpretation_ok, "response_pass": not failures,
            "mismatches": failures, "response": response}


def main():
    cases = read_rows(CASES, "intent_cases.jsonl")
    summary = Counter()
    rows = []
    for case in cases:
        row = {"id": case["id"], "group": case["group"]}
        for name, parser in (("baseline", understand), ("context", understand_context)):
            outcome = evaluate(case, parser)
            row[name] = outcome
            for key in ("interpretation_pass", "response_pass"):
                summary[f"{case['group']}.{name}.{key}"] += outcome[key]
        rows.append(row)
    print(json.dumps({"summary": dict(summary), "cases": rows}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
