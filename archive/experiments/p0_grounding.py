"""Prospective paired pilot of partially explicit purpose descriptions."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from archive.experiments.p0 import Search, decode, score, summarize
from archive.experiments.p0_design import KINDS, design, message
from experiments.compound import A, B, D, M
from experiments.purpose_guard import grounded
from experiments.sony_mixed import C, X
from experiments.sony_routes import cached_plan

from .p0_followup import tasks as previous_tasks


def tasks():
    data = []
    for explicit, phrase in [(A, "착용감"), (B, "운동 중 빠짐"), (D, "연결 안정성")]:
        for implicit, detail in [
            (A, "회의 두 시간 뒤에도 귀 안쪽이 묵직해지는지"),
            (B, "버스를 잡으러 뛰면 이어버드가 흘러내리는지"),
            (D, "번화가에서 음악이 잠깐씩 사라지는지"),
        ]:
            if implicit == explicit:
                continue
            for first in [True, False]:
                gated, free = (phrase, detail) if first else (detail, phrase)
                key = explicit if first else implicit
                query = f"WF-C500과 WF-1000XM4 비교 중이야. 멀티포인트 명시 제품만 {gated} 관련 후기를 살펴줘. {free} 경험은 두 모델 모두 궁금해."
                data.append(
                    {
                        "query": query,
                        "rules": [M],
                        "filters": {
                            a: [M] if a == key else [] for a in [explicit, implicit]
                        },
                        "targets": {
                            a: [X] if a == key else [C, X] for a in [explicit, implicit]
                        },
                    }
                )
    assert (
        len(
            {d["query"] for d in data}
            - {r["query"] for r in design()["rows"] + previous_tasks()}
        )
        == 12
    )
    return data


def main(folder, live):
    from experiments.llm import ApiModel

    data = tasks()
    folder.mkdir(exist_ok=True, parents=True)
    spec = folder / "design.json"
    if not spec.exists():
        spec.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    if json.loads(spec.read_text()) != data:
        raise ValueError("design mismatch")

    def fetch(job):
        i, k = job
        return cached_plan(
            folder / f"{i:02}-{k}.json",
            message(data[i]["query"], k),
            ApiModel(max_completion_tokens=2048) if live else None,
        )

    jobs = [(i, k) for i in range(12) for k in KINDS[i % 3 :] + KINDS[: i % 3]]
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(fetch, jobs))
    engine = Search(Path("runs/full/reviews.jsonl"))
    results = {}
    for (i, k), rec in zip(jobs, answers, strict=True):
        try:
            plan = decode(rec["raw"], k)
        except ValueError:
            plan = None
        row = data[i]
        checked, evidence, question = (
            grounded(row["query"], plan) if plan else (None, {}, None)
        )
        for name, p in [("original", plan), ("raw", plan), ("grounded", checked)]:
            metric = score(engine, row, p, validate=name == "original")
            if name == "grounded":
                metric.update(evidence=evidence, question=question)
                if question:
                    metric["status"] = "clarify"
            results.setdefault(k + "_" + name, []).append(metric)
    summary = {k: summarize(v) for k, v in results.items()}
    (folder / "report.json").write_text(
        json.dumps(
            {
                "tasks": data,
                "responses": answers,
                "jobs": jobs,
                "results": results,
                "summary": summary,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print({k: (v["ok"], v["silent_scope_errors"]) for k, v in summary.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    main(args.folder, args.live)
