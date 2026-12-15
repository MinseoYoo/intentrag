"""Post-hoc sensitivity check, separate from the frozen validation policy."""

import json
from pathlib import Path

from archive.experiments.p0 import Search, decode, score, summarize, validate_archive
from archive.experiments.p0_design import KINDS
from experiments.compound import Plan
from experiments.compound_check import prune


def retain_if_no_cue(query, plan):
    filtered = prune(query, plan)
    if filtered.aspects:
        return filtered
    return Plan(
        filtered.rules,
        plan.aspects,
        frozenset((r, a) for r, a in plan.edges if r in filtered.rules),
    )


def check(engine, archive):
    validate_archive(archive)
    result = {}
    for k in KINDS:
        runs = []
        for row in archive["rows"]:
            try:
                plan = retain_if_no_cue(
                    row["query"], decode(row["responses"][k]["raw"], k)
                )
            except ValueError:
                plan = None
            runs.append(score(engine, row, plan, drop_extra=False))
        result[k] = {
            "all": summarize(runs),
            "implicit": summarize(
                [
                    v
                    for v, r in zip(runs, archive["rows"], strict=True)
                    if r["group"] == "implicit"
                ]
            ),
            "cases": runs,
        }
    return result


if __name__ == "__main__":
    archive = json.loads(Path("experiments/results/p0-records.json").read_text())
    print(
        json.dumps(
            check(Search(Path("runs/full/reviews.jsonl")), archive),
            ensure_ascii=False,
            indent=2,
        )
    )
