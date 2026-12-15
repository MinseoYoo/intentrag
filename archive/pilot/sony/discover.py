"""List Sony model and variant candidates. No automatic admission to P0."""

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

from pilot.sony.extract import ACCESSORY, NAME


def discover(path):
    with path.open("rb") as source:
        for i, line in enumerate(source, 1):
            if not line.endswith(b"\n"):
                continue
            head = (
                line[: line.find(b'"average_rating"')]
                if b'"average_rating"' in line
                else line
            )
            if not re.search(
                rb"(?i)wf[ -]?(?:1000xm4|ls900n|c500)|linkbuds[ -]?s", head
            ):
                continue
            r = json.loads(line)
            if not NAME.search(r["title"]):
                continue
            details = r.get("details") or {}
            if not (
                r["title"].lower().startswith("sony ")
                or details.get("Brand", "").lower() == "sony"
            ):
                continue
            yield {
                "parent_asin": r["parent_asin"],
                "line": i,
                "title": r["title"],
                "brand": details.get("Brand"),
                "part": details.get("Item model number"),
                "color": details.get("Color"),
                "rating_count": r["rating_number"],
                "accessory_flag": bool(ACCESSORY.search(r["title"])),
            }


def observed(path, parents):
    counts = Counter()
    with path.open("rb") as f:
        for line in f:
            if not line.endswith(b"\n"):
                continue
            ix = line.rfind(b'"parent_asin": "')
            if ix < 0 or line[ix + 16 : ix + 26] in parents:
                r = json.loads(line)
                if r["parent_asin"].encode() in parents:
                    counts[(r["parent_asin"], r["asin"])] += 1
    return counts


if __name__ == "__main__":
    source = Path(sys.argv[1])
    candidates = sorted(discover(source), key=lambda r: -r["rating_count"])
    csv_out = csv.DictWriter(sys.stdout, fieldnames=list(candidates[0]))
    csv_out.writeheader()
    csv_out.writerows(candidates)
    if len(sys.argv) > 2:
        parents = {r["parent_asin"].encode() for r in candidates}
        for pair, n in observed(Path(sys.argv[2]), parents).most_common():
            print(*pair, n, file=sys.stderr)
