"""Inventory lexical candidates across the fixed corpus; emit exact source spans."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .discovery_pilot import ROOT

PATTERNS = {
    "comfort": r"comfort|hurt|pain|pressure|sore",
    "retention": r"fall.?out|falling out|stay.?put|stay in|stays in|don't come out|stay in place",
    "connection": r"disconnect|dropp.{0,25}connect|connect.{0,25}(?:solid|stable|excellent|problem)|connectivity is solid",
}
NEGATIVE = {
    "comfort": r"uncomfortable|hurt|pain|pressure|sore",
    "retention": r"fall.?out|falling out",
    "connection": r"disconnect|dropp.{0,25}connect",
}


def inventory(source):
    corpus = [json.loads(line) for line in source.read_text().splitlines()]
    candidates = []
    counts = defaultdict(Counter)
    for row in corpus:
        for topic, pattern in PATTERNS.items():
            matches = []
            for sentence in re.finditer(r"[^.!?]+[.!?]?", row["text"]):
                text = sentence.group()
                if re.search(pattern, text, re.IGNORECASE):
                    matches.append((sentence.start(), sentence.end(), text))
            if matches:
                counts[topic][row["model"]] += 1
            for start, end, text in matches:
                candidates.append(
                    {
                        "topic": topic,
                        "rid": row["rid"],
                        "model": row["model"],
                        "line": row["line"],
                        "parent_asin": row["parent_asin"],
                        "quote": text,
                        "start": start,
                        "end": end,
                        "lexical_polarity": "negative_cue"
                        if re.search(NEGATIVE[topic], text, re.IGNORECASE)
                        else "positive_cue",
                        "status": "lexical_candidate_not_gold",
                    }
                )
    return corpus, candidates, {k: dict(v) for k, v in counts.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/evidence-audit")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    source = ROOT / "runs/full/reviews.jsonl"
    corpus, candidates, counts = inventory(source)
    (args.output / "candidates.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in candidates)
    )
    manifest = {
        "corpus_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "reviews": len(corpus),
        "lexical_review_counts": counts,
        "sentences": len(candidates),
        "scope": "Lexical enumeration; negation and product attribution require review",
    }
    (args.output / "inventory.json").write_text(json.dumps(manifest, indent=2))
    with (ROOT / "pilot/sony/aspect_examples.csv").open() as source:
        old = {int(r["line"]) for r in csv.DictReader(source)}
    selected = []
    grouped = defaultdict(list)
    for row in candidates:
        if row["line"] not in old:
            grouped[row["topic"], row["model"], row["lexical_polarity"]].append(row)
    for key, rows in sorted(grouped.items()):
        # Deterministic candidate ordering; not an evidence sufficiency decision.
        for row in sorted(rows, key=lambda r: (len(r["quote"]), r["rid"])):
            if 65 <= len(row["quote"]) <= 350:
                selected.append(row)
                break
    (args.output / "new-candidates.json").write_text(json.dumps(selected, indent=2))
    print(json.dumps(manifest))
    for row in selected:
        print(
            row["topic"],
            row["model"],
            row["line"],
            row["lexical_polarity"],
            row["quote"],
        )


if __name__ == "__main__":
    main()
