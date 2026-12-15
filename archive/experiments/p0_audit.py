"""Create an auditable paired error ledger and descriptive family resampling."""

import csv
import json
import random
from collections import defaultdict
from pathlib import Path

from archive.experiments.p0_design import KINDS


def outcome(r):
    if r["status"] != "executed":
        return r["status"]
    if r["ok"]:
        return "pass"
    if r["scope_ok"]:
        return "plan_only"
    return "wrong_scope"


def paired_range(cases, left, right, draws=10000):
    # Keep the six design groups equally represented and resample paired templates.
    groups = defaultdict(lambda: defaultdict(int))
    for c in cases:
        groups[c["group"]][c["family"]] += int(c[left]["ok"]) - int(c[right]["ok"])
    strata = [list(group.values()) for group in groups.values()]
    rng = random.Random(20261212)
    samples = sorted(
        sum(sum(rng.choices(values, k=len(values))) for values in strata)
        * 100
        / len(cases)
        for _ in range(draws)
    )
    return [round(samples[int(p * draws)], 2) for p in (0.025, 0.975)]


def audit(archive, result, folder):
    data = result["cases"]
    with (folder / "p0-audit.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "id",
                "family",
                "query",
                "planner",
                "outcome",
                "missing",
                "extra",
                "edge_difference",
                "off_target",
                "missing_pairs",
                "raw_outcome",
                "guard_outcome",
            ]
        )
        for i, (row, d) in enumerate(zip(archive["rows"], data, strict=True), 1):
            if row["family"] != d["family"]:
                raise ValueError("mixed runs")
            for k in KINDS:
                v = d[k]
                err = v.get("errors", {})
                writer.writerow(
                    [
                        i,
                        row["family"],
                        row["query"],
                        k,
                        outcome(v),
                        err.get("omission"),
                        err.get("extra"),
                        err.get("edges"),
                        v.get("off_target"),
                        v.get("missing_pairs"),
                        outcome(d[k + "_raw"]),
                        outcome(d[k + "_guard"]),
                    ]
                )
    return {k: paired_range(data, "graph", k) for k in ("flat", "decompose")}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    ranges = audit(
        json.loads((folder / "p0-records.json").read_text()),
        json.loads((folder / "p0-results.json").read_text()),
        folder,
    )
    print(ranges)
