"""Synthetic contract test only. Neither independent requests nor human grades."""

import csv
import json
import sys
from pathlib import Path

from pilot.sony.audit import audit, rows
from archive.pilot.sony.compare import prepare, score
from pilot.sony.extract import MODELS, extract
from archive.pilot.sony.tag import tag


def write(path, records):
    with path.open("x") as f:
        for r in records:
            print(json.dumps(r, ensure_ascii=False), file=f)


def demo(out):
    out.mkdir(parents=True, exist_ok=False)
    root = out / "synthetic"
    meta, source, mapping = out / "meta", out / "source", out / "mapping.csv"
    write(
        meta,
        [{"parent_asin": f"P{i}", "title": "Sony " + m} for i, m in enumerate(MODELS)],
    )
    mapping.write_text(
        "model,asin,parent_asin,color,status,source\n"
        + "".join(
            f"{m},A{i},P{i},black,accept,synthetic\n" for i, m in enumerate(MODELS)
        )
    )
    texts = [
        "wind call they could hear me clearly",
        "wind call they cannot hear me",
        "call they could hear me clearly",
    ]
    records = [
        {"asin": f"A{i}", "parent_asin": f"P{i}", "user_id": str(j), "text": text}
        for i, text in enumerate(texts)
        for j in range(2)
    ]
    records.extend(
        dict(records[0], text=texts[2], user_id=str(j)) for j in range(2, 22)
    )
    write(source, records)
    extract(meta, source, mapping, root, True, fixture=True)
    audit(root)
    form = root / "labels.csv"
    with form.open() as f:
        labels = list(csv.reader(f))
    with form.open("w") as f:
        w = csv.writer(f)
        w.writerow(labels[0])
        for rid, model, text, *_ in labels[1:]:
            w.writerow(
                [
                    rid,
                    model,
                    text,
                    "yes" if "wind" in text else "no",
                    "unknown",
                    "send",
                    "yes",
                    "negative" if "cannot" in text else "positive",
                    text.strip(),
                ]
            )
    write(root / "tags.jsonl", [tag(r) for r in rows(root / "reviews.jsonl")])
    write(
        root / "queries.jsonl",
        [
            {
                "id": i,
                "family": i,
                "models": [MODELS[i % 3]],
                "conditions": ["wind"],
                "text": f"합성 {i} 바람 속 통화 {MODELS[i % 3]}",
            }
            for i in range(12)
        ],
    )
    write(
        root / "gold.jsonl",
        [
            {
                "id": i,
                "state": ["present", "absent", "unknown"][i % 3],
                "allowed": [MODELS[0]] if i % 3 == 0 else [],
            }
            for i in range(12)
        ],
    )
    prepare(root)
    for name in ["grader1", "grader2"]:
        write(
            root / (name + ".jsonl"),
            [
                {
                    "index": r["index"],
                    "screen": True,
                    "evidence": True,
                    "hit": r["response"]["state"] == "present",
                    "violation": False,
                }
                for r in rows(root / "blind.jsonl")
            ],
        )
    result = score(root)
    result["synthetic_only"] = True
    (out / "contract.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    print(demo(Path(sys.argv[1])))
