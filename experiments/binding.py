"""Controlled development replay on real catalog rows and BM25 rankings."""

import csv
import hashlib
import json
import re
import sys
from pathlib import Path

from pilot.sony.audit import rows
from pilot.sony.download import FILES, REVISION

from .evidence_search import BM25, QUERIES

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "multipoint": ("WF-1000XM4", "WF-LS900N"),
    "listed_2021": ("WF-1000XM4", "WF-C500"),
}


def catalog(path):
    with (ROOT / "pilot/sony/models.csv").open() as f:
        ids = {
            r["parent_asin"]: r["model"]
            for r in csv.DictReader(f)
            if r["status"] == "accept"
        }
    facts = {}
    checksum = hashlib.sha256()
    with path.open("rb") as f:
        for i, line in enumerate(f, 1):
            checksum.update(line)
            if not any(pid.encode() in line for pid in ids):
                continue
            record = json.loads(line)
            pid = record["parent_asin"]
            if pid not in ids:
                continue
            detail = record["details"]
            facts[ids[pid]] = {
                "parent": pid,
                "line": i,
                "part": detail["Item model number"],
                "first_available": detail["Date First Available"],
                "multipoint_fields": [
                    n
                    for n, v in enumerate(record["features"])
                    if re.search(r"\bmultipoint\b", v, re.IGNORECASE)
                ],
            }
    if checksum.hexdigest() != FILES["meta"][2] or set(facts) != set(ids.values()):
        raise ValueError("catalog mismatch")
    return facts


from intentrag.search import allocate


def replay(facts, rankings, examples, k=20, *, balanced=False):
    cases = []
    for rule, expected in EXPECTED.items():
        selected = sorted(
            m
            for m, v in facts.items()
            if (
                v["multipoint_fields"]
                if rule == "multipoint"
                else v["first_available"].endswith("2021")
            )
        )
        if tuple(selected) != expected:
            raise ValueError("unexpected catalog set")
        for aspect, ranked in rankings.items():
            for kind in ["independent", "dependent"]:
                explicit = list(expected) if kind == "independent" else []
                for transmit in [True, False]:
                    ids = explicit or (selected if transmit else [])
                    if balanced:
                        if kind != "dependent" or not transmit:
                            continue
                        top = allocate(ranked, ids, k)
                    else:
                        top = [r for r in ranked if not ids or r["model"] in ids][:k]
                    hits = [
                        r["line"]
                        for r in top
                        if (aspect, r["model"], r["line"]) in examples
                        and r["model"] in selected
                    ]
                    cases.append(
                        {
                            "rule": rule,
                            "aspect": aspect,
                            "kind": kind,
                            "transmit": transmit,
                            "catalog_ids": selected,
                            "review_ids": ids,
                            "ranked_lines": [r["line"] for r in top],
                            "known_hits": hits,
                            "off_target": sum(r["model"] not in selected for r in top),
                            "represented": sorted(
                                {r["model"] for r in top} & set(selected)
                            ),
                        }
                    )
    return cases


def run(meta, source):
    facts = catalog(meta)
    with (ROOT / "pilot/sony/aspect_examples.csv").open() as f:
        gold = {(r["aspect"], r["model"], int(r["line"])) for r in csv.DictReader(f)}
    index = BM25(rows(source))
    rankings = {a: index.rank(q) for a, q in QUERIES.items()}
    return {
        "scope": "controlled development replay, no task completion judgments",
        "revision": REVISION,
        "reviews_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "catalog": facts,
        "cases": replay(facts, rankings, gold),
        "ten_per_model": replay(facts, rankings, gold, balanced=True),
    }


if __name__ == "__main__":
    print(json.dumps(run(*map(Path, sys.argv[1:])), indent=2))
