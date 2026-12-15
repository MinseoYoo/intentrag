"""Build private evaluation packets from frozen local copies and score human audits."""

import argparse
import csv
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

from pilot.sony.audit import rows

from .judge import FIELDS, read_grades, score


def sheet(path, fields, records):
    with path.open("x", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(records)


def load(path):
    return json.loads(path.read_text())


def save(path, obj):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seal(root):
    files = [
        p
        for folder in ("inputs", "p0/frozen")
        for p in (root / folder).rglob("*")
        if p.is_file()
    ]
    hashes = {str(p.relative_to(root)): digest(p) for p in files}
    path = root / "freeze.json"
    if path.exists() and hashes != load(path):
        raise ValueError("frozen inputs changed")
    save(path, hashes)


def retrieval(root):
    source = root / "inputs"
    folder = root / "p0"
    records = rows(folder / "frozen/blind.jsonl")
    old = rows(source / "previous/blind.jsonl")
    with (folder / "frozen/crosswalk.csv").open() as f:
        links = {int(r["previous_index"]): int(r["index"]) for r in csv.DictReader(f)}
    assert set(links) == set(range(len(old))) and len(set(links.values())) == len(old)
    assert all(
        dict(r, index=links[r["index"]]) == records[links[r["index"]]] for r in old
    )
    assert [r["index"] for r in records] == list(range(len(records)))
    groups = defaultdict(list)
    for r in records:
        groups[r["target"], r["aspect"]].append(r["index"])
    rng = random.Random(20261212)
    selected = [i for key in sorted(groups) for i in rng.sample(groups[key], 5)]
    save(
        folder / "strata.json",
        {
            "seed": 20261212,
            "overlap": len(old),
            "random": selected,
            "sizes": {"/".join(k): len(v) for k, v in groups.items()},
        },
    )
    data = load(source / "comparison.json")
    diagnostics = {}
    for method, run in data["runs"].items():
        diagnostics[method] = [
            {
                **{k: c[k] for k in ("model", "aspect")},
                "found_in_20_of_2": sum(
                    p is not None and 0 < p <= 20 for p in c["positions"].values()
                ),
            }
            for c in run["cases"]
        ]
    save(folder / "known_examples.json", diagnostics)
    # Per-model rankings suffice for ten slots each, including model-local RRF.
    binding = load(source / "binding-v2.json")
    balanced = {}
    for method in ("by_model", "stem_filtered", "dense_filtered", "rrf_filtered"):
        cases = {(c["model"], c["aspect"]): c for c in data["runs"][method]["cases"]}
        counts = []
        for task in binding["ten_per_model"]:
            found = sum(
                0 < rank <= 10
                for m in task["catalog_ids"]
                for rank in cases[m, task["aspect"]]["positions"].values()
                if rank is not None
            )
            counts.append(
                {
                    "rule": task["rule"],
                    "aspect": task["aspect"],
                    "found": found,
                    "possible": 4,
                }
            )
        balanced[method] = counts
    save(folder / "balanced-examples.json", balanced)
    audit(root)


def audit(root):
    folder = root / "p0"
    records = rows(folder / "frozen/blind.jsonl")
    status = score(
        folder / "ratings",
        root / "inputs/reviews.jsonl",
        root / "inputs/comparison.json",
    )
    if status["resolved"]:
        # Keep the original CSV contract; adjudicator identity travels in note.
        with (folder / "ratings/consensus.csv").open() as f:
            for row in csv.DictReader(f):
                actor, sep, reason = row["note"].partition(" | ")
                if not sep or not actor.strip() or not reason.strip():
                    raise ValueError("consensus note must contain adjudicator | reason")
    status["evaluation"] = "LLM 자동 평가"
    specs = [folder / f"grader{i}/spec.json" for i in (1, 2)]
    status["models"] = [load(p)["model"] if p.exists() else None for p in specs]
    status["same_model"] = (
        (len(set(status["models"])) == 1) if all(status["models"]) else None
    )
    save(folder / "status.json", status)
    selected = load(folder / "strata.json")["random"]
    hard = sorted(set(status["disputed"]).union(*status["pending"]))
    grades = read_grades(folder / "ratings/grader1.csv", records)
    resolution = folder / "ratings/consensus.csv"
    if resolution.exists():
        grades.update(read_grades(resolution, records, True))
    usable = set(range(len(records))).difference(
        *status["pending"], status["unresolved"]
    )
    summary = {}
    for name, ids in (("random", selected), ("difficult", hard)):
        # A new sample version never overwrites a human decision.
        version = hashlib.sha256(json.dumps(ids).encode()).hexdigest()[:12]
        base = folder / f"{name}-{version}"
        save(base.with_suffix(".json"), [records[i] for i in ids])
        path = base.with_suffix(".csv")
        if not path.exists():
            sheet(path, FIELDS, [{"index": i} for i in ids])
        human = read_grades(path, records)
        if set(human) != set(ids):
            raise ValueError("wrong human sample")
        paired = [i for i in ids if i in usable and human[i] is not None]
        errors = sum(human[i] != grades[i] for i in paired)
        summary[name] = {
            "sheet": path.name,
            "selected": len(ids),
            "paired": len(paired),
            "agreement": (len(paired) - errors) / len(paired) if paired else None,
            "error_rate": errors / len(paired) if paired else None,
        }
        summary[name]["initial_raters"] = {}
        for n in (1, 2):
            initial = read_grades(folder / f"ratings/grader{n}.csv", records)
            measured = [
                i for i in ids if human[i] is not None and initial.get(i) is not None
            ]
            errors = sum(human[i] != initial[i] for i in measured)
            summary[name]["initial_raters"][str(n)] = {
                "paired": len(measured),
                "errors": errors,
                "error_rate": errors / len(measured) if measured else None,
            }
    save(folder / "human-status.json", summary)


def answer_coverage(packet):
    """Classify the rendered model rows in the frozen extractive answer format."""
    from .purpose_guard import LABEL

    headings = {label: aspect for aspect, label in LABEL.items()}
    rendered = {}
    aspect = None
    for line in packet["answer"].splitlines():
        if line in headings:
            aspect = headings[line]
            continue
        if line == "검색된 후기가 없습니다.":
            continue
        model, separator, body = line.partition(" · ")
        if aspect is None or not separator or (model, aspect) in rendered:
            raise ValueError("unexpected answer format")
        citations = [
            c
            for c in packet["citations"]
            if (c["model"], c["aspect"]) == (model, aspect)
        ]
        if citations and all(
            f"{c['claim']} [후기 {c['line']}]" in body for c in citations
        ):
            state = "cited"
        elif (
            not citations
            and body == "검색 결과에서 이 목적을 확인할 수 있는 선별 근거가 부족합니다."
        ):
            state = "withheld"
        else:
            raise ValueError("citation metadata does not match rendered answer")
        rendered[model, aspect] = state
    return [
        {
            "id": packet["id"],
            "model": model,
            "aspect": aspect,
            "state": rendered.get((model, aspect), "omitted"),
        }
        for aspect, models in packet["targets"].items()
        for model in models
    ]


def answers(root):
    src = root / "inputs/answers"
    key = load(src / "private-key.json")
    tasks = load(root / "inputs/p0-grounding.json")["tasks"]
    docs = {r["line"]: r for r in rows(root / "inputs/reviews.jsonl")}
    packets, checks = [], []
    for a in load(src / "answers.json"):
        task = tasks[key[a["id"]]["task"]]
        assert task["query"] == a["query"]
        sources = {}
        for c in a["citations"]:
            doc = docs[c["line"]]
            assert (
                doc["model"] == c["model"]
                and doc["rid"] == c["rid"]
                and c["quote"]
                and c["quote"] in doc["text"]
            )
            sources[str(c["line"])] = doc["text"]
            checks.append(
                {
                    "id": a["id"],
                    "line": c["line"],
                    "in_scope": c["model"] in task["targets"].get(c["aspect"], []),
                }
            )
        packets.append(dict(**a, targets=task["targets"], sources=sources))
    save(root / "p1/packets.json", packets)
    save(root / "p1/citation-checks.json", checks)
    save(
        root / "p1/answer-coverage.json",
        [r for p in packets for r in answer_coverage(p)],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["retrieval", "answers", "audit"])
    p.add_argument("root", type=Path)
    args = p.parse_args()
    seal(args.root)
    globals()[args.action](args.root)
