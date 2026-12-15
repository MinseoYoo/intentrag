"""Validate separately collected requests and independently annotated evidence."""

import csv
import hashlib
import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from pilot.sony.audit import rows
from pilot.sony.extract import MODELS

from .evidence_search import QUERIES

ROOT = Path(__file__).resolve().parents[1]


def normalized(text):
    return "".join(
        c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum()
    )


def validate(requests, gold, reviews, blocked, known):
    if not requests or len(gold) != len(requests):
        raise ValueError("missing requests or gold")
    labels = {g["id"]: g for g in gold}
    if len(labels) != len(gold) or set(labels) != {q["id"] for q in requests}:
        raise ValueError("duplicate or missing IDs")
    docs = {x["rid"]: x for x in reviews}
    seen = {normalized(x) for x in known}
    groups = {}
    evidence = {"dev": set(), "test": set()}
    counts = Counter()
    for q in requests:
        if set(q) != {"id", "family", "split", "text", "source_id"} or any(
            not isinstance(v, str) or not v.strip() for v in q.values()
        ):
            raise ValueError("request schema")
        key = normalized(q["text"])
        split = q["split"]
        if key in seen or not key or split not in evidence:
            raise ValueError("duplicate, prior or invalid request")
        seen.add(key)
        for field in ["family", "source_id"]:
            k = (field, normalized(q[field]))
            if not k[1] or groups.setdefault(k, split) != split:
                raise ValueError("split leakage")
        label = labels[q["id"]]
        branches = label.get("objectives", [label])
        if (
            not isinstance(branches, list)
            or not branches
            or any(not isinstance(b, dict) for b in branches)
        ):
            raise ValueError("missing objectives")
        if "objectives" in label and (
            set(label) != {"id", "objectives"}
            or len({b.get("aspect") for b in branches}) != len(branches)
        ):
            raise ValueError("mixed or duplicate objectives")
        for g in branches:
            if not {
                "aspect",
                "kind",
                "state",
                "conditions",
                "allowed",
                "rationale",
                "evidence",
            } <= set(g):
                raise ValueError("incomplete objective")
            if (
                g["aspect"] not in QUERIES
                or g["kind"] not in ("single", "independent", "dependent")
                or g["state"] not in ("present", "absent", "unknown")
            ):
                raise ValueError("invalid axes")
            if (
                not isinstance(g["conditions"], list)
                or not g["conditions"]
                or not all(isinstance(x, str) and x.strip() for x in g["conditions"])
                or not g["rationale"].strip()
            ):
                raise ValueError("missing conditions or rationale")
            allowed = set(g["allowed"])
            if not allowed <= set(MODELS) or bool(allowed) != (g["state"] == "present"):
                raise ValueError("allowed models")
            referenced = set()
            for item in g["evidence"]:
                rid = item["rid"]
                r = docs.get(rid)
                if (
                    not r
                    or r["model"] != item["model"]
                    or not item["quote"].strip()
                    or item["quote"] not in r["text"]
                ):
                    raise ValueError("invalid evidence")
                if split == "test" and r["line"] in blocked:
                    raise ValueError("development evidence")
                evidence[split].add(rid)
                referenced.add(r["model"])
            if not allowed <= referenced or (
                g["state"] == "absent" and referenced != set(MODELS)
            ):
                raise ValueError("missing supporting model")
            counts[(split, g["aspect"], g["kind"], g["state"])] += 1
    if not all(any(q["split"] == s for q in requests) for s in evidence):
        raise ValueError("both splits required")
    if evidence["dev"] & evidence["test"]:
        raise ValueError("shared evidence")
    return {
        "n": len(requests),
        "cells": {"/".join(k): v for k, v in sorted(counts.items())},
    }


def check(root, source):
    files = [root / "requests.jsonl", root / "gold.jsonl", source]
    with (ROOT / "pilot/sony/aspect_examples.csv").open() as f:
        blocked = {int(x["line"]) for x in csv.DictReader(f)}
    ranked = json.loads((ROOT / "experiments/results/retrieval-dev.json").read_text())
    if (
        hashlib.sha256(source.read_bytes()).hexdigest()
        != ranked["sha256"]["reviews.jsonl"]
    ):
        raise ValueError("unexpected review corpus")
    blocked.update(
        line
        for run in ranked["runs"].values()
        for c in run["cases"]
        for line in c["top20"]
    )
    known = list(QUERIES.values()) + [
        x["text"] for x in rows(ROOT / "archive/pilot/sony/scenarios.jsonl")
    ]
    known.extend(
        x[3]
        for x in json.loads((ROOT / "experiments/demo.json").read_text())["queries"]
    )
    from .compound_run import TASKS
    from .hypotheses import LIMITS, cases
    from .p0_design import dataset
    from .sony_mixed import CASES
    from .sony_routes import REFERENCE, request

    known.extend(row["query"] for row in dataset())
    known.extend(LIMITS)
    known.extend(c[0] for c in cases() + CASES + TASKS)
    known.extend(request(c) for c in json.loads(REFERENCE.read_text())["cases"])
    report = validate(*(rows(p) for p in files), blocked, known)
    report["sha256"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files
    }
    return report


if __name__ == "__main__":
    print(json.dumps(check(*map(Path, sys.argv[1:])), indent=2))
