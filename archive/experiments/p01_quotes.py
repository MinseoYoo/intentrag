"""Paired clause citations and end-to-end evidence coverage."""

import argparse
import csv
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from archive.experiments.p0 import Search, decode, score
from archive.experiments.p0_design import KINDS, message
from archive.experiments.p1 import answer
from experiments.compound import A, B, D, M, Y
from experiments.purpose_guard import grounded
from experiments.sony_mixed import C, L, X, resolve
from experiments.sony_routes import cached_plan
from pilot.sony.audit import rows


def tasks():
    data = []
    for i, (a, b, left, right) in enumerate(
        [
            (A, B, "귓속이 뻐근해지는지", "운동 중 빠짐"),
            (B, D, "고개를 흔들어도 그대로 붙어 있는지", "연결 안정성"),
            (D, A, "환승할 때 소리가 멎는지", "착용감"),
            (B, A, "운동 중 고정력", "저녁까지 끼면 눌리는지"),
        ]
    ):
        rule, words, ids, eligible = (
            (M, "멀티포인트 명시", [C, X], [X])
            if i % 2 == 0
            else (Y, "Amazon 최초 등록 2021년", [C, L], [C])
        )
        for reverse in (False, True):
            gated, free = (right, left) if reverse else (left, right)
            q = f"{' 및 '.join(ids)} 중 {words} 제품을 골라줘. 그 제품에 대해서만 {gated} 후기를 보고, {free} 쪽은 두 제품 모두 살펴줘."
            filters = {k: [rule] if k == (b if reverse else a) else [] for k in (a, b)}
            data.append(
                {
                    "query": q,
                    "rules": [rule],
                    "filters": filters,
                    "targets": {
                        k: eligible if rs else ids for k, rs in filters.items()
                    },
                }
            )
    return data


def instruction(row, k):
    return (
        message(row["query"], k)
        + "\n출력 객체에 proof 키를 추가한다. proof는 후기 목적 코드를 키로 갖는 객체다. 목적마다 purpose(목적을 나타낸 질문 원문 그대로), scope(해당 목적의 상품 범위를 지시하는 원문 그대로), conditions(적용 조건 코드에서 그 사양을 언급한 원문으로의 매핑)를 기록한다. 원문을 번역하거나 줄임표로 생략하지 않는다."
    )


def supported(q, p, proof):
    if not isinstance(proof, dict) or set(proof) != p.aspects:
        return False
    for a, v in proof.items():
        if not isinstance(v, dict) or set(v) != {"purpose", "scope", "conditions"}:
            return False
        cond = v["conditions"]
        if not isinstance(cond, dict) or set(cond) != {r for r, b in p.edges if b == a}:
            return False
        if not all(
            isinstance(t, str) and len(t.strip()) >= 2 and t in q
            for t in (v["purpose"], v["scope"], *cond.values())
        ):
            return False
    return True


def collect(folder, live):
    from experiments.llm import ApiModel

    data = tasks()
    folder.mkdir(parents=True, exist_ok=True)
    spec = folder / "design.json"
    if not spec.exists():
        spec.write_text(json.dumps(data, ensure_ascii=False))
    if json.loads(spec.read_text()) != data:
        raise ValueError("changed design")
    jobs = [(i, k) for i in range(len(data)) for k in KINDS[i % 3 :] + KINDS[: i % 3]]

    def fetch(job):
        i, k = job
        return cached_plan(
            folder / f"{i}-{k}.json",
            instruction(data[i], k),
            ApiModel(max_completion_tokens=2048) if live else None,
        )

    with ThreadPoolExecutor(6) as pool:
        records = list(pool.map(fetch, jobs))
    return data, jobs, records


def evaluate(folder, live):
    data, jobs, records = collect(folder, live)
    source = Path("runs/full/reviews.jsonl")
    search = Search(source)
    docs = {r["line"]: r for r in rows(source)}
    with Path("pilot/sony/aspect_examples.csv").open() as f:
        annotations = {
            (r["aspect"], r["model"], int(r["line"])): r for r in csv.DictReader(f)
        }
    report = []
    for (i, k), record in zip(jobs, records, strict=True):
        row = data[i]
        q = row["query"]
        try:
            obj = json.loads(record["raw"])
            if not isinstance(obj, dict):
                raise TypeError("bad object")
            proof = obj.pop("proof", None)
            plan = decode(json.dumps(obj), k)
        except (ValueError, TypeError):
            plan = None
        for mode in ("raw", "clause", "quote"):
            p = plan
            if p and mode == "clause":
                p = grounded(q, p)[0]
            if p and mode == "quote" and not supported(q, p, proof):
                p = None
            metric = score(search, row, p, validate=False)
            result = {
                "task": i,
                "kind": k,
                "mode": mode,
                "metric": metric,
                "status": "invalid"
                if plan is None
                else "clarify"
                if p is None
                else "executed",
            }
            if p and p.aspects:
                trace = search.search(resolve(q), p, "full")
                payload = answer(q, trace, annotations, docs)
                cited = {(c["aspect"], c["model"]) for c in payload["citations"]}
                expected = {(a, m) for a, ms in row["targets"].items() for m in ms}
                result.update(
                    answer=payload,
                    correct=sum(
                        c["model"] in row["targets"].get(c["aspect"], [])
                        for c in payload["citations"]
                    ),
                    covered=len(expected & cited),
                )
            report.append(result)
    totals = []
    for k in KINDS:
        for mode in ("raw", "clause", "quote"):
            batch = [r for r in report if r["kind"] == k and r["mode"] == mode]
            totals.append(
                {
                    "kind": k,
                    "mode": mode,
                    "ok": sum(r["metric"]["ok"] for r in batch),
                    "clarify": sum(r["status"] == "clarify" for r in batch),
                    "invalid": sum(r["status"] == "invalid" for r in batch),
                    "wrong_scope": sum(
                        r["status"] == "executed" and not r["metric"]["scope_ok"]
                        for r in batch
                    ),
                    "answers_with_citations": sum(
                        bool(r.get("answer", {}).get("citations")) for r in batch
                    ),
                    "correct": sum(r.get("correct", 0) for r in batch),
                    "cites": sum(
                        len(r.get("answer", {}).get("citations", [])) for r in batch
                    ),
                    "covered": sum(r.get("covered", 0) for r in batch),
                }
            )
    (folder / "report.json").write_text(
        json.dumps(
            {
                "tasks": data,
                "jobs": jobs,
                "responses": records,
                "results": report,
                "summary": totals,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(json.dumps(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    evaluate(args.folder, args.live)
