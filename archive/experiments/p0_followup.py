"""Prospective paired pilot of partially explicit purpose descriptions."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from archive.experiments.p0 import Search, decode, score, summarize
from archive.experiments.p0_design import KINDS, design, message
from archive.experiments.p0_sensitivity import retain_if_no_cue
from experiments.compound import A, B, D, M
from experiments.sony_mixed import C, X
from experiments.sony_routes import cached_plan


def tasks():
    data = []
    for explicit, phrase in [(A, "착용감"), (B, "운동 중 빠짐"), (D, "연결 안정성")]:
        for implicit, detail in [
            (A, "오후 내내 꽂아도 귓바퀴가 눌리지 않는지"),
            (B, "계단을 급히 내려가도 귀에서 벗어나지 않는지"),
            (D, "인파 속에서 재생음이 중간중간 사라지는지"),
        ]:
            if implicit == explicit:
                continue
            for first in [True, False]:
                gated, free = (phrase, detail) if first else (detail, phrase)
                key = explicit if first else implicit
                query = f"WF-C500과 WF-1000XM4를 놓고 고민 중이야. {gated} 부분은 멀티포인트 명시 모델로 좁혀서, {free} 부분은 두 기종 모두 후기에서 확인해 줘."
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
        len({d["query"] for d in data} - {r["query"] for r in design()["rows"]}) == 12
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
        for name in ("original", "retain", "raw"):
            p = (
                retain_if_no_cue(row["query"], plan)
                if plan and name == "retain"
                else plan
            )
            results.setdefault(k + "_" + name, []).append(
                score(
                    engine,
                    row,
                    p,
                    validate=name != "raw",
                    drop_extra=name == "original",
                )
            )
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
