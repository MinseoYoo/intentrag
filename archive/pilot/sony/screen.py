"""Report AI screening separately from human P0 labels and the P1 decision."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from pilot.sony.audit import rows
from pilot.sony.download import REVISION
from pilot.sony.extract import MODELS


def screen(root):
    if json.loads((root / "manifest.json").read_text()).get("origin") != REVISION:
        raise ValueError("review line numbers require the verified release")
    with Path(__file__).with_name("screening.csv").open() as f:
        entries = list(csv.DictReader(f))
    decisions = {int(x["line"]): x["decision"] for x in entries}
    reviews = rows(root / "reviews.jsonl")
    candidates = {r["line"] for r in reviews if r["candidate"]}
    if len(entries) != len(decisions) or set(decisions) != candidates:
        raise ValueError(
            ("missing or stale screening", sorted(candidates ^ set(decisions)))
        )
    summary = {}
    for m in MODELS:
        group = [r for r in reviews if r["model"] == m]
        selected = [r for r in group if r["candidate"]]
        direct = [
            r
            for r in selected
            if decisions[r["line"]] in ("positive", "negative", "mixed")
        ]
        summary[m] = {
            "total": len(group),
            "candidates": len(selected),
            "reasons": Counter(decisions[r["line"]] for r in selected),
            "direct": len(direct),
            "authors": len({r["author"] for r in direct if r["author"]}),
            "verified_direct": sum(r["verified"] is True for r in direct),
        }
    return {
        "scope": "AI screening of keyword candidates only",
        "models": summary,
        "author_threshold": sum(r["authors"] >= 2 for r in summary.values()) >= 2,
    }


if __name__ == "__main__":
    print(json.dumps(screen(Path(sys.argv[1])), indent=2))
