"""Generate a human annotation queue and compute evidence coverage."""

import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

from .extract import MODELS


def rows(path):
    with path.open() as f:
        return [json.loads(line) for line in f]


def audit(root):
    manifest = json.loads((root / "manifest.json").read_text())
    data = rows(root / "reviews.jsonl")
    queue = []
    counts = {}
    for model in MODELS:
        group = sorted([r for r in data if r["model"] == model], key=lambda r: r["rid"])
        rest = [r for r in group if not r["candidate"]]
        selected = [r for r in group if r["candidate"]] + random.Random(42).sample(
            rest, min(30, len(rest))
        )
        queue.extend(selected)
        counts[model] = {"total": len(group), "queued": len(selected)}
    form = root / "labels.csv"
    if not form.exists():
        with form.open("x") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "rid",
                    "model",
                    "text",
                    "wind",
                    "walking",
                    "direction",
                    "reaction",
                    "polarity",
                    "quote",
                ]
            )
            for r in queue:
                w.writerow([r["rid"], r["model"], r["text"]] + [""] * 6)
    with form.open() as f:
        labels = list(csv.DictReader(f))
    if [x["rid"] for x in labels] != [x["rid"] for x in queue]:
        raise ValueError("queue changed")
    valid = []
    pending = missed = 0
    for r, x in zip(queue, labels):
        if not x["direction"]:
            pending += 1
            continue
        if (
            any(
                x[k] not in ("yes", "no", "unknown")
                for k in ["wind", "walking", "reaction"]
            )
            or x["direction"] not in ("send", "receive", "both", "unknown")
            or x["polarity"] not in ("positive", "negative", "mixed", "unknown")
        ):
            raise ValueError(r["rid"])
        if (
            x["wind"] == x["reaction"] == "yes"
            and x["direction"] in ("send", "both")
            and x["polarity"] != "unknown"
        ):
            if not x["quote"].strip() or x["quote"] not in r["text"]:
                raise ValueError("missing exact quote")
            valid.append(
                {
                    **r,
                    "walking": x["walking"],
                    "quote": x["quote"],
                    "polarity": x["polarity"],
                }
            )
            missed += int(not r["candidate"])
    for model in MODELS:
        group = [r for r in valid if r["model"] == model]
        counts[model].update(
            valid=len(group),
            authors=len({r["author"] for r in group if r["author"]}),
            polarity=Counter(r["polarity"] for r in group),
        )
    ready = (
        manifest["full"]
        and not pending
        and not missed
        and sum(x["authors"] >= 2 for x in counts.values()) >= 2
    )
    result = {
        "full": manifest["full"],
        "models": counts,
        "pending": pending,
        "missed": missed,
        "ready": ready,
    }
    (root / "audit.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    print(audit(Path(sys.argv[1])))
