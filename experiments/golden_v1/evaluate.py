"""Frozen first-response regression benchmark. Run from any directory."""

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def records(path):
    result = {}
    for line in path.read_text().splitlines():
        row = json.loads(line)
        if row["id"] in result:
            raise ValueError(f"Duplicate request in {path}: {row['id']}")
        result[row["id"]] = row
    return result


def judge(label, answers):
    errors = set()
    expected = label["status"]
    if not answers or answers[0].get("status") != expected:
        errors.add("first_status")
    if expected == "ready" and not any(
        p["product"] in label["eligible"]
        for p in (answers[0].get("recommendations", []) if answers else [])
    ):
        errors.add("first_group_misses_purpose")
    for section in answers:
        picks = section.get("recommendations", [])
        if (section.get("status") == "ready") != bool(picks):
            errors.add("inconsistent_section")
        for pick in picks:
            pid = pick["product"]
            if pid not in label["eligible"]:
                errors.add("confirmed_ineligible_or_unknown")
                continue
            if any(
                not set(group).intersection(pick.get("sources", []))
                for group in label["required"][pid]
            ):
                errors.add("missing_required_evidence")
        for alt in section.get("alternatives", []):
            if alt["product"] not in label.get("unknown_alternatives", []):
                errors.add("invalid_alternative")
            if not alt.get("uncertainty"):
                errors.add("undisclosed_uncertainty")
    return sorted(errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "candidate", nargs="?", type=Path, default=HERE / "baseline.jsonl"
    )
    args = parser.parse_args()
    for name, digest in json.loads((HERE / "lock.json").read_text()).items():
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != digest:
            parser.error(f"Frozen v1 file changed: {name}")
    labels = records(HERE / "labels.jsonl")
    baseline = records(HERE / "baseline.jsonl")
    candidate = records(args.candidate)
    if labels.keys() != candidate.keys() or labels.keys() != baseline.keys():
        parser.error("Request IDs differ from the frozen evaluation")
    totals = [0, 0]
    for key, label in labels.items():
        before, after = [
            judge(label, rows[key]["response"]) for rows in (baseline, candidate)
        ]
        totals[0] += not before
        totals[1] += not after
        print(
            key,
            ("FAIL" if before else "PASS"),
            "->",
            ("FAIL" if after else "PASS"),
            ", ".join(after),
        )
    print(f"Baseline {totals[0]}/{len(labels)} | Candidate {totals[1]}/{len(labels)}")


if __name__ == "__main__":
    main()
