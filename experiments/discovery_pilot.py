"""Replay the two existing parsers on fixed, synthetic, nameless recommendation requests."""
import json
from collections import Counter
from pathlib import Path

from prototype.context_parser import understand_context
from prototype.first_response import first_response, understand

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "runs/discovery-pilot/cases.json"
XM, LS, C5 = "sony.wf-1000xm4", "sony.wf-ls900n", "sony.wf-c500"
GOLD = {
    "multipoint": {XM: {"src.xm4.multipoint"}, LS: {"src.ls900n.multipoint"}},
    "longest": {XM: {"src.xm4.specs"}},
    "five": {XM: {"src.xm4.specs"}, C5: {"src.c500.specs"}},
    "combined": {XM: {"src.xm4.multipoint", "src.xm4.specs"},
                 LS: {"src.ls900n.multipoint", "src.ls900n.specs"}},
}


def evaluate(arm, message, goal):
    answer = first_response(message, parser=arm)
    cards = answer["sections"].get("recommendations", [])
    returned = {c["product_id"]: sorted({e["source_id"] for e in c["evidence"]}) for c in cards}
    status = "matched" if goal in GOLD else "no_match" if goal in {"seven", "twelve"} else "insufficient_evidence"
    passed = answer["status"] == status and "recommendations" in answer["sections"]
    if goal in GOLD:
        allowed = GOLD[goal]
        passed = passed and 0 < len(cards) <= 2 and all(
            pid in allowed and allowed[pid].issubset(sources) for pid, sources in returned.items())
    else:
        passed = passed and not cards
    return {"expected": status, "status": answer["status"], "products_and_sources": returned, "pass": passed}


def main():
    records = []
    for case, family, message in json.loads(CASES.read_text()):
        row = {"id": case, "family": family, "message": message}
        for name, parser in (("baseline", understand), ("context", understand_context)):
            row[name] = evaluate(parser, message, family)
        records.append(row)
    summary = {}
    for arm in ("baseline", "context"):
        counts = Counter()
        for row in records:
            counts[row[arm]["expected"]] += int(row[arm]["pass"])
        summary[arm] = dict(counts)
    print(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
