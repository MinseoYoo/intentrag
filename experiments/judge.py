"""Read two blinded assessments, requiring complete judgments before ranking metrics."""

import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import mean

from pilot.sony.audit import rows

from .pool import build_records

FIELDS = ["index", "relevance", "polarity", "quote", "note"]


def read_grades(path, records, consensus=False):
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"{path.name}: invalid header")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path.name}: invalid columns")
            i = int(row["index"])
            if i in result or not 0 <= i < len(records):
                raise ValueError(f"{path.name}: duplicate or unknown index {i}")
            label, polarity, quote, note = (row[k].strip() for k in FIELDS[1:])
            if not any([label, polarity, quote, note]) and not consensus:
                result[i] = None
                continue
            if label not in ("0", "1", "2") or polarity not in (
                "positive",
                "negative",
                "mixed",
                "unknown",
            ):
                raise ValueError(f"{path.name}: invalid judgment {i}")
            r = records[i]
            if (
                label != "0" and (r["target"] != r["model"] or not quote)
            ) or quote not in r["text"]:
                raise ValueError(f"{path.name}: model or quote mismatch {i}")
            if consensus and not note:
                raise ValueError(f"missing consensus reason {i}")
            result[i] = (int(label), polarity)
    return result


def dcg(grades):
    return sum((2**value - 1) / math.log2(i + 2) for i, value in enumerate(grades))


def metrics(report, records, final):
    labels = {
        (r["aspect"], r["target"], r["line"]): final[r["index"]][0] for r in records
    }
    result = {}
    for method, run in report["runs"].items():
        result[method] = {}
        for k in (5, 20):
            scores = []
            hits = []
            for case in run["cases"]:
                key = (case["aspect"], case["model"])
                ideal = dcg(
                    sorted(
                        (v for x, v in labels.items() if x[:2] == key), reverse=True
                    )[:k]
                )
                ranked = [labels[(*key, line)] for line in case["top20"][:k]]
                if ideal:
                    scores.append(dcg(ranked) / ideal)
                hits.append(2 in ranked)
            result[method][k] = {
                "pooled_ndcg": mean(scores) if scores else None,
                "ndcg_cases": len(scores),
                "direct_hits": sum(hits),
                "cases": len(hits),
            }
    return result


def score(root, source, report_path):
    records = rows(root / "blind.jsonl")
    if not records or records != build_records(source, report_path):
        raise ValueError("blind records differ from source or ranking pool")
    paths = [root / f"grader{i}.csv" for i in (1, 2)]
    grades = [read_grades(path, records) for path in paths]
    consent = root / "consensus.csv"
    resolved = {}
    if consent.exists():
        paths.append(consent)
        resolved = read_grades(consent, records, True)
    indices = set(range(len(records)))
    missing = [sorted(indices - set(g)) for g in grades]
    pending = [sorted(i for i in indices if g.get(i) is None) for g in grades]
    paired = indices - set(pending[0]) - set(pending[1])
    disputed = {i for i in paired if grades[0][i] != grades[1][i]}
    if set(resolved) - disputed:
        raise ValueError("consensus index is not disputed")
    final = {i: grades[0][i] for i in paired - disputed} | resolved
    complete = len(final) == len(records)
    return {
        "total": len(records),
        "paired": len(paired),
        "initial_agreement": len(paired) - len(disputed),
        "missing_rows": missing,
        "pending": pending,
        "disputed": sorted(disputed),
        "unresolved": sorted(disputed - set(resolved)),
        "resolved": sorted(resolved),
        "complete": complete,
        "sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths + [root / "blind.jsonl", report_path]
        },
        "metrics": metrics(json.loads(report_path.read_text()), records, final)
        if complete
        else None,
    }


if __name__ == "__main__":
    print(json.dumps(score(*map(Path, sys.argv[1:])), indent=2))
