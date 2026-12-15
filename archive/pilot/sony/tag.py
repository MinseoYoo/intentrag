"""Detect reaction and environmental conditions within the same sentence."""

import json
import re
import sys
from pathlib import Path

from pilot.sony.audit import rows
from pilot.sony.extract import WIND

POSITIVE = re.compile(
    r"\b(?:could|can|able to) hear me (?:clearly|fine|well)|\bheard me clearly|\bpeople can hear me\b|\bmy voice was clear\b"
)
NEGATIVE = re.compile(
    r"\b(?:couldn't|can't|cannot|could not|can not|barely) hear me\b|\bother person would hear gaps\b"
)


def tag(r):
    evidence = []
    for sentence in re.split(
        r"(?<=[.!?])\s+|<br\s*/?>", r["text"], flags=re.IGNORECASE
    ):
        s = sentence.lower().replace("’", "'")
        positive = bool(POSITIVE.search(s))
        negative = bool(NEGATIVE.search(s))
        if not (positive or negative):
            continue
        wind = bool(WIND.search(s)) and not re.search(
            r"\b(?:no|without|not) (?:any )?wind(y)?\b|\bwind (?:up|chime)|\ba breeze\b(?! outside)",
            s,
        )
        evidence.append(
            {
                "text": sentence,
                "wind": bool(wind),
                "walking": bool(re.search(r"\bwalk(ing|ed)?\b", s)),
                "polarity": "mixed"
                if positive and negative
                else "negative"
                if negative
                else "positive",
            }
        )
    # Never combine a walking mention with wind or a reaction from another sentence.
    first = (
        evidence[0]
        if evidence
        else {"wind": False, "walking": False, "polarity": "unknown"}
    )
    return {
        "rid": r["rid"],
        "send": bool(evidence),
        "reaction": bool(evidence),
        "wind": first["wind"],
        "walking": first["walking"],
        "polarity": first["polarity"],
        "spans": evidence,
    }


def expand(reviews):
    for r in reviews:
        if "spans" not in r:
            yield r
        else:
            for span in r["spans"]:
                yield {**r, **span}


if __name__ == "__main__":
    root = Path(sys.argv[1])
    with (root / "tags.jsonl").open("x") as f:
        for r in rows(root / "reviews.jsonl"):
            print(json.dumps(tag(r)), file=f)
