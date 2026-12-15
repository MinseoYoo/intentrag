"""Aggregate blinded judgments without imputing missing labels."""

import argparse
from collections import Counter
from pathlib import Path

from pilot.sony.audit import rows

from .evaluation_packets import load, save
from .judge import dcg, read_grades


def summarize(root):
    p0 = root / "p0"
    ratings = p0 / "ratings"
    records = rows(ratings / "blind.jsonl")
    status = load(p0 / "status.json")
    initial = read_grades(ratings / "grader1.csv", records)
    excluded = set(status["disputed"]).union(*status["pending"])
    final = {i: grade for i, grade in initial.items() if i not in excluded}
    consensus = ratings / "consensus.csv"
    if consensus.exists():
        final.update(read_grades(consensus, records, True))
    groups = {}
    labels = {}
    for row in records:
        key = row["target"], row["aspect"]
        index = row["index"]
        label = final[index][0] if index in final else None
        groups.setdefault(key, []).append(label)
        labels[key + (row["line"],)] = label

    def evaluate(positions):
        grades = [labels.get(key) for key in positions]
        known = [grade for grade in grades if grade is not None]
        return {
            "ranked": len(grades),
            "judged": len(known),
            "relevant": sum(grade > 0 for grade in known),
            "direct": known.count(2),
            "direct_hit": True
            if 2 in known
            else False
            if len(known) == len(grades)
            else None,
        }

    runs = load(root / "inputs/comparison.json")["runs"]
    ranked = {}
    for method, run in runs.items():
        ranked[method] = {}
        for k in (5, 20):
            cases = {}
            for case in run["cases"]:
                key = case["model"], case["aspect"]
                positions = [key + (line,) for line in case["top20"][:k]]
                result = evaluate(positions)
                pool = groups[key]
                if None not in pool:
                    ideal = dcg(sorted(pool, reverse=True)[:k])
                    result["pooled_ndcg"] = (
                        dcg([labels[pos] for pos in positions]) / ideal
                        if ideal
                        else None
                    )
                cases["/".join(key)] = result
            ranked[method][k] = cases

    binding = load(root / "inputs/binding-v2.json")
    balanced = {}
    for method in ("by_model", "stem_filtered", "dense_filtered", "rrf_filtered"):
        lists = {
            (case["model"], case["aspect"]): case["top20"]
            for case in runs[method]["cases"]
        }
        tasks = []
        for task in binding["ten_per_model"]:
            aspect = task["aspect"]
            by_model = {
                model: evaluate(
                    [(model, aspect, line) for line in lists[model, aspect][:10]]
                )
                for model in task["catalog_ids"]
            }
            tasks.append({"rule": task["rule"], "aspect": aspect, "models": by_model})
        balanced[method] = tasks
    line_models = {row["line"]: row["model"] for row in records}
    shared = [
        {
            "rule": task["rule"],
            "aspect": task["aspect"],
            "outside_pool": sum(
                line not in line_models for line in task["ranked_lines"]
            ),
            "models": {
                model: evaluate(
                    [
                        (model, task["aspect"], line)
                        for line in task["ranked_lines"]
                        if line_models.get(line) == model
                    ]
                )
                for model in task["catalog_ids"]
            },
        }
        for task in binding["cases"]
        if task["kind"] == "dependent" and task["transmit"]
    ]
    save(
        p0 / "rank-summary.json",
        {
            "evaluation": "LLM 자동 평가",
            "strata": {
                "/".join(key): {
                    "total": len(values),
                    "judged": len(values) - values.count(None),
                }
                for key, values in groups.items()
            },
            "rankings": ranked,
            "ten_per_model": balanced,
            "shared": shared,
        },
    )

    p1 = root / "p1"
    packets = load(p1 / "packets.json")
    path = p1 / "answers-v3"
    verdicts, states = Counter(), Counter()
    judged = []
    for index, item in enumerate(packets):
        result = path / f"{index}.json"
        if result.exists():
            data = load(result)
            verdicts.update(claim["verdict"] for claim in data["claims"])
            states.update(pair["state"] for pair in data["pairs"])
            judged.append(item["id"])
    save(
        p1 / "semantic-summary.json",
        {
            "evaluation": "LLM 자동 평가",
            "answers": len(packets),
            "judged": len(judged),
            "unjudged": [item["id"] for item in packets if item["id"] not in judged],
            "claims": dict(verdicts),
            "pairs": dict(states),
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    summarize(parser.parse_args().root)
