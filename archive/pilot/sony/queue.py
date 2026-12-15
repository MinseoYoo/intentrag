"""Generate a compact local evidence index without changing human labels."""

import json
import re
import sys
from pathlib import Path

from pilot.sony.audit import rows
from pilot.sony.extract import CALL, WIND


def windows(text):
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    spans = []
    for match in WIND.finditer(text):
        a, b = max(0, match.start() - 220), min(len(text), match.end() + 220)
        if spans and a <= spans[-1][1]:
            spans[-1] = (spans[-1][0], b)
        else:
            spans.append((a, b))
    return [text[a:b] for a, b in spans]


def index(root):
    for r in rows(root / "reviews.jsonl"):
        if not r["candidate"]:
            continue
        excerpts = windows(r["text"])
        yield {
            "model": r["model"],
            "rid": r["rid"],
            "line": r["line"],
            "asin": r["asin"],
            "near_call": any(CALL.search(w) for w in excerpts),
            "excerpts": excerpts,
        }


if __name__ == "__main__":
    for item in index(Path(sys.argv[1])):
        print(json.dumps(item, ensure_ascii=False))
