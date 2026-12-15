"""Offline extractive answer pilot and blinded local study packets."""

import argparse
import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

from archive.experiments.p0 import Search, decode
from experiments.evaluation_packets import sheet
from experiments.evidence_search import QUERIES, tokens
from experiments.purpose_guard import LABEL
from experiments.sony_mixed import resolve
from pilot.sony.audit import rows


def excerpt(text, aspect):
    spans = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    terms = set(tokens(QUERIES[aspect]))
    return max(spans, key=lambda s: len(terms & set(tokens(s))))


def answer(query, trace, annotations, docs):
    lines = []
    citations = []
    for aspect, ranked in sorted(trace["reviews"].items()):
        lines.append(LABEL[aspect])
        if not ranked:
            lines.append("검색된 후기가 없습니다.")
        for model in sorted({m for m, _ in ranked}):
            found = []
            for m, i in ranked:
                ann = annotations.get((aspect, m, i))
                if m != model or not ann:
                    continue
                doc = docs[i]
                quote = excerpt(doc["text"], aspect)
                if doc["model"] != m or quote not in doc["text"]:
                    raise ValueError("source mismatch")
                found.append(f"{ann['reason']} [후기 {i}]")
                citations.append(
                    {
                        "aspect": aspect,
                        "model": m,
                        "line": i,
                        "rid": doc["rid"],
                        "quote": quote,
                        "claim": ann["reason"],
                    }
                )
            lines.append(
                model
                + " · "
                + (
                    " / ".join(found)
                    if found
                    else "검색 결과에서 이 목적을 확인할 수 있는 선별 근거가 부족합니다."
                )
            )
    return {"query": query, "answer": "\n".join(lines), "citations": citations}


def prepare(out):
    source = Path("runs/full/reviews.jsonl")
    engine = Search(source)
    docs = {r["line"]: r for r in rows(source)}
    with Path("pilot/sony/aspect_examples.csv").open() as f:
        annotations = {
            (r["aspect"], r["model"], int(r["line"])): r for r in csv.DictReader(f)
        }
    archive = json.loads(Path("experiments/results/p0-grounding.json").read_text())
    out.mkdir(parents=True, exist_ok=False)
    key = {}
    packets = []
    counts = {}
    rng = random.Random(83461)
    ordered = list(archive["tasks"])
    for (i, k), rec in zip(archive["jobs"], archive["responses"], strict=True):
        if k not in ("graph", "flat"):
            continue
        task = ordered[i]
        plan = decode(rec["raw"], k)
        trace = engine.search(resolve(task["query"]), plan, "full")
        item = answer(task["query"], trace, annotations, docs)
        code = f"B{rng.getrandbits(48):012x}"
        item["id"] = code
        key[code] = {"task": i, "planner": k}
        packets.append(item)
        count = counts.setdefault(k, Counter())
        count["answers"] += 1
        count["with_citations"] += bool(item["citations"])
        count["citations"] += len(item["citations"])
        count["requested_scope_citations"] += sum(
            c["model"] in task["targets"].get(c["aspect"], [])
            for c in item["citations"]
        )
    cited = {c["line"] for item in packets for c in item["citations"]}
    sources = {
        i: {k: docs[i][k] for k in ("rid", "model", "text")} for i in sorted(cited)
    }
    (out / "sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2))
    rng.shuffle(packets)
    for filename, obj in [("answers", packets), ("private-key", key)]:
        (out / (filename + ".json")).write_text(
            json.dumps(obj, ensure_ascii=False, indent=2)
        )
    for n in (1, 2):
        sheet(
            out / f"judge{n}.csv",
            [
                "id",
                "requirements_met",
                "claims_supported",
                "uncertainty_appropriate",
                "note",
            ],
            [{"id": p["id"]} for p in packets],
        )
    for arm in (0, 1):
        ids = [
            code
            for code, k in key.items()
            if (k["task"] + arm) % 2 == int(k["planner"] == "flat")
        ]
        rng.shuffle(ids)
        byid = {p["id"]: p for p in packets}
        (out / f"tasks{arm}.json").write_text(
            json.dumps([byid[i] for i in ids], ensure_ascii=False, indent=2)
        )
        sheet(
            out / f"session{arm}.csv",
            [
                "id",
                "participant",
                "decision",
                "reason",
                "seconds",
                "followups",
                "external_searches",
            ],
            [{"id": i} for i in ids],
        )
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    counts = prepare(parser.parse_args().output)
    print(json.dumps(counts, indent=2))
