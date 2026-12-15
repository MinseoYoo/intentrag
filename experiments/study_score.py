"""Score completed human sheets. Empty sheets yield zero observations and null rates."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

from .evaluation_packets import load, save


def answers(root):
    ids = {a["id"] for a in load(root / "p1/packets.json")}
    raters = []
    for n in (1, 2):
        with (root / f"p1/human/judge{n}.csv").open() as f:
            records = list(csv.DictReader(f))
        if len(records) != len(ids) or {r["id"] for r in records} != ids:
            raise ValueError("invalid answer IDs")
        judged = {}
        for r in records:
            v = tuple(
                r[k]
                for k in (
                    "requirements_met",
                    "claims_supported",
                    "uncertainty_appropriate",
                )
            )
            if not any(v):
                continue
            if (
                v[0] not in ("0", "1")
                or v[1] not in ("0", "1", "NA")
                or v[2] not in ("0", "1")
            ):
                raise ValueError("incomplete answer judgment")
            judged[r["id"]] = v
        raters.append(judged)
    common = set(raters[0]) & set(raters[1])
    return {
        "total": len(ids),
        "judged": list(map(len, raters)),
        "paired": len(common),
        "agreement": sum(raters[0][i] == raters[1][i] for i in common) / len(common)
        if common
        else None,
    }


def sessions(root):
    groups = defaultdict(list)
    seen = set()
    with (root / "p2/sessions.csv").open() as f:
        for r in csv.DictReader(f):
            case = int(r["task"][1:]) - 1
            if (
                r["task"] != f"S{case + 1:02}"
                or not 0 <= case < 8
                or not r["participant"].isdigit()
            ):
                raise ValueError("invalid task or participant")
            key = (r["participant"], case)
            arm = ("intentrag", "sequential")[(int(r["participant"]) + case) % 2]
            if key in seen or r["arm"] != arm or r["completed"] not in ("0", "1"):
                raise ValueError("invalid allocation or completion")
            seen.add(key)
            vals = (
                int(r["completed"]),
                int(r["followups"]),
                int(r["external_searches"]),
                float(r["seconds"]),
            )
            if min(vals) < 0:
                raise ValueError("negative measurement")
            groups[arm].append(vals)
    return {
        arm: {
            "tasks": len(g),
            "completed": sum(v[0] for v in g),
            "completion_rate": sum(v[0] for v in g) / len(g) if g else None,
            "followups": sum(v[1] for v in g),
            "external_searches": sum(v[2] for v in g),
            "median_seconds": median(v[3] for v in g) if g else None,
        }
        for arm in ("intentrag", "sequential")
        for g in [groups[arm]]
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    args = p.parse_args()
    save(args.root / "p1/human/status.json", answers(args.root))
    save(args.root / "p2/status.json", sessions(args.root))
