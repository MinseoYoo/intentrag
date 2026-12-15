"""Local, blinded development pool. Empty decisions must be filled independently."""

import csv
import hashlib
import json
import random
import sys
from pathlib import Path

from pilot.sony.audit import rows


def build_records(source, report_path):
    report = json.loads(report_path.read_text())
    if hashlib.sha256(source.read_bytes()).hexdigest() != report["sha256"][source.name]:
        raise ValueError("wrong review corpus")
    docs = {r["line"]: r for r in rows(source)}
    keys = sorted(
        {
            (c["aspect"], c["model"], line)
            for r in report["runs"].values()
            for c in r["cases"]
            for line in c["top20"]
        }
    )
    random.Random(42).shuffle(keys)
    records = []
    for i, (aspect, target, line) in enumerate(keys):
        r = docs[line]
        records.append(
            {
                "index": i,
                "aspect": aspect,
                "target": target,
                "model": r["model"],
                "line": line,
                "rid": r["rid"],
                "text": r["text"],
            }
        )
    return records


def prepare(source, report_path, out, previous=None):
    records = build_records(source, report_path)
    mapping = []
    if previous:
        new = {(r["aspect"], r["target"], r["rid"]): r["index"] for r in records}
        for old in rows(previous / "blind.jsonl"):
            i = new[old["aspect"], old["target"], old["rid"]]
            if dict(old, index=i) != records[i]:
                raise ValueError("mismatched records")
            mapping.append((old["index"], i))
    out.mkdir(exist_ok=False, parents=True)
    if previous:
        with (out / "crosswalk.csv").open("x", newline="") as f:
            w = csv.writer(f)
            w.writerow(["previous_index", "index"])
            w.writerows(mapping)
    (out / "blind.jsonl").write_text("".join(json.dumps(x) + "\n" for x in records))
    for reviewer in (1, 2):
        with (out / f"grader{reviewer}.csv").open("x", newline="") as f:
            w = csv.writer(f)
            w.writerow(["index", "relevance", "polarity", "quote", "note"])
            w.writerows([i, "", "", "", ""] for i in range(len(records)))
    return {
        "pairs": len(records),
        "reviews": len({x["line"] for x in records}),
        "wrong_model": sum(r["target"] != r["model"] for r in records),
    }


if __name__ == "__main__":
    print(prepare(*map(Path, sys.argv[1:])))
