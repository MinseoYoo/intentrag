"""Replay real Sony review rankings against frozen relevance judgments."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from experiments.judge import read_grades

DEFAULT_RUN = Path(__file__).resolve().parents[1] / "runs" / "eval-llm-20261212"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def direct_hit(slots):
    labels = [slot["relevance"] for slot in slots]
    if 2 in labels:
        return True
    return None if None in labels else False


def report_case(aspect, targets, lines, line_models, relevance):
    slots = []
    for line in lines:
        model = line_models[line]
        grade = relevance.get((model, aspect, line)) if model in targets else 0
        slots.append({"line": line, "model": model, "relevance": grade})
    model_hits = {
        model: direct_hit([slot for slot in slots if model == slot["model"]])
        for model in targets
    }
    return {
        "aspect": aspect, "targets": targets, "slots": slots,
        "direct_hit": direct_hit(slots),
        "off_target": sum(slot["model"] not in targets for slot in slots),
        "model_hits": model_hits,
        "all_models_covered": False if False in model_hits.values() else (
            None if None in model_hits.values() else True
        ),
    }


def aggregate(cases):
    hits = [hit for case in cases for hit in case["model_hits"].values()]
    return {
        "cases": len(cases),
        "direct_hit": sum(case["direct_hit"] is True for case in cases),
        "direct_hit_unjudged": sum(case["direct_hit"] is None for case in cases),
        "all_models_covered": sum(case["all_models_covered"] is True for case in cases),
        "model_hits": hits.count(True), "target_pairs": len(hits),
        "off_target": sum(case["off_target"] for case in cases),
        "direct_slots": sum(slot["relevance"] == 2 for case in cases for slot in case["slots"]),
        "unjudged_slots": sum(slot["relevance"] is None for case in cases for slot in case["slots"]),
        "slots": sum(len(case["slots"]) for case in cases),
    }


def compare(run):
    ratings = run / "p0" / "ratings"
    with (ratings / "blind.jsonl").open(encoding="utf-8") as data:
        records = [json.loads(line) for line in data]
    initial = read_grades(ratings / "grader1.csv", records)
    status = load(run / "p0" / "status.json")
    excluded = set(status["disputed"]).union(*status["pending"])
    final = {index: rating for index, rating in initial.items() if index not in excluded}
    final.update(read_grades(ratings / "consensus.csv", records, True))
    relevance = {
        (row["target"], row["aspect"], row["line"]): final[row["index"]][0]
        for row in records if row["index"] in final
    }
    line_models = {row["line"]: row["model"] for row in records}
    rankings = load(run / "inputs" / "comparison.json")["runs"]
    binding = load(run / "inputs" / "binding-v2.json")
    single, combined = defaultdict(list), defaultdict(list)
    for name in ("global", "model_terms", "by_model"):
        for case in rankings[name]["cases"]:
            single[name].append(report_case(
                case["aspect"], [case["model"]], case["top20"][:5], line_models, relevance
            ))

    # Both arms already know the eligible product IDs. Only the per-product budget differs.
    for task in binding["cases"]:
        if task["kind"] == "dependent" and task["transmit"]:
            combined["shared"].append(report_case(
                task["aspect"], task["catalog_ids"], task["ranked_lines"], line_models, relevance
            ))
    for task in binding["ten_per_model"]:
        combined["per_model"].append(report_case(
            task["aspect"], task["catalog_ids"], task["ranked_lines"], line_models, relevance
        ))
    return {
        "labels": {"judged": len(final), "total": len(records), "type": "blinded LLM judgments"},
        "single": {name: {"summary": aggregate(cases), "cases": cases} for name, cases in single.items()},
        "combined": {name: {"summary": aggregate(cases), "cases": cases} for name, cases in combined.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    print(json.dumps(compare(parser.parse_args().run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
