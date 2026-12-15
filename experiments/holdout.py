"""Freeze synthetic scope cases, then compare executors with one shared plan per case."""

import argparse
import csv
from pathlib import Path
from statistics import median
from time import perf_counter

from intentrag import ReviewIndex
from intentrag.plan import A, B, D, M, Y, Z, clarify, decode, execute, message, prune
from intentrag.search import allocate
from intentrag.sony import C, L, X, matches, resolve
from pilot.sony.audit import rows

from .compound_run import reference, scope
from .evaluation_packets import digest, load, save, seal
from .sony_routes import cached_plan

CASES = [
    (
        "업무용 후보 WF-C500, LinkBuds S를 메모해 뒀어. 화상회의가 중간에 조용해졌다 돌아온 경험은 둘 다 궁금해. 착용감 항목에는 멀티포인트가 명시된 것만 넣어 줘.",
        [M],
        {D: [], A: [M]},
        {D: [C, L], A: [L]},
        False,
    ),
    (
        "출퇴근용 메모를 두 칸으로 만들고 있어. WF-C500과 LinkBuds S의 착용감 칸은 두 줄, 연결 안정성 칸은 멀티포인트 명시 모델 한 줄로 채워 줘.",
        [M],
        {A: [], D: [M]},
        {A: [C, L], D: [L]},
        False,
    ),
    (
        "구매표의 행은 WF-1000XM4와 링크버즈 S야. Amazon 최초 등록이 2021년이면 운동 후기를 붙이고, 그 행이 비어도 연결 안정성 열은 꼭 채워 줘.",
        [Y],
        {B: [Y], D: []},
        {B: [X], D: [X, L]},
        False,
    ),
    (
        "두 제품 WF-1000XM4, 링크버즈 S 중 Amazon 최초 등록 2021년이라는 제한은 연결 안정성 열로 옮겨 줘. 운동 후기는 두 행 모두 필요해.",
        [Y],
        {D: [Y], B: []},
        {D: [X], B: [X, L]},
        False,
    ),
    (
        "선물 메모에 WF-C만 남아 있어. 이걸로 장시간 착용감을 확인할 수 있어?",
        [],
        {A: []},
        {},
        True,
    ),
    (
        "후보표가 비면 빈 채로 돌려줘. WF-C500과 LinkBuds S 중 Amazon 최초 등록이 2023년인 제품의 운동 후기를 원해.",
        [Z],
        {B: [Z]},
        {B: []},
        False,
    ),
    (
        "WF-1000XM4로 하루를 보내려 해. 오전에 귀가 눌려 점심 전에 빼게 되는지, 퇴근 후 운동할 때는 잘 붙어 있는지 각각 알려줘.",
        [],
        {A: [], B: []},
        {A: [X], B: [X]},
        False,
    ),
    (
        "WF-C500과 LinkBuds S를 한 표에 놓고 싶어. 멀티포인트 명시 행에는 운동 중 고정력을, Amazon 최초 등록이 2021년인 행에는 장시간 착용감을 채워 줘.",
        [M, Y],
        {B: [M], A: [Y]},
        {B: [L], A: [C]},
        False,
    ),
]


def sequential(index, ids, plan, transmit):
    selected = {r: {m for m in ids if matches(index.catalog[m], r)} for r in plan.rules}
    ranked = {}
    for a in sorted(plan.aspects):
        eligible = set(ids)
        for r, b in plan.edges:
            if b == a:
                eligible &= selected[r]
        ranked[a] = []
        if eligible:
            scope_ids = sorted(eligible if transmit else ids)
            quota = 20 // len(plan.aspects)
            docs = allocate(
                index.rankings[a], scope_ids, quota - quota % len(scope_ids)
            )
            ranked[a] = [(d["model"], d["line"]) for d in docs]
    return {
        "reviews": ranked,
        "calls": int(bool(selected)) + sum(bool(v) for v in ranked.values()),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("mode", choices=["freeze", "oracle", "live", "cached", "regression"])
    p.add_argument("--model")
    p.add_argument("--stem", action="store_true", help="use English Snowball BM25")
    args = p.parse_args()
    seal(args.root)
    base = args.root / "p1"
    cases = base / "synthetic.json"
    if args.mode == "freeze":
        if cases.exists():
            raise FileExistsError(cases)
        save(
            cases,
            [
                {
                    "id": f"S{i + 1:02}",
                    "source": "synthetic",
                    "query": q,
                    "rules": r,
                    "filters": f,
                    "targets": t,
                    "clarify": c,
                }
                for i, (q, r, f, t, c) in enumerate(CASES)
            ],
        )
        save(
            base / "design.json",
            {
                "sha256": digest(cases),
                "budget": 20,
                "clarify": "unresolved model identifier; valid filters with zero candidates execute an empty result",
                "planner": "shared graph; current SDK prune/clarify",
            },
        )
        return
    assert digest(cases) == load(base / "design.json")["sha256"]
    index = ReviewIndex(
        load(args.root / "inputs/binding-v2.json")["catalog"],
        rows(args.root / "inputs/reviews.jsonl"),
        stem=args.stem,
    )
    with Path("pilot/sony/aspect_examples.csv").open() as f:
        examples = {
            (r["aspect"], r["model"], int(r["line"])) for r in csv.DictReader(f)
        }
    model = None
    if args.mode == "live":
        from .llm import ApiModel

        model = ApiModel(max_completion_tokens=2048)
        if model.metadata.model_name != args.model:
            raise ValueError("specify configured model")
    cache = base / "plans"
    cache.mkdir(exist_ok=True)
    results = []
    new_api_calls = 0
    dataset = load(cases)
    if args.mode == "regression":
        dataset = [
            dict(r, id=f"R{i + 1:03}", clarify=False)
            for i, r in enumerate(load(args.root / "inputs/p0-records.json")["rows"])
        ]
    for case in dataset:
        gold = reference(case["rules"], case["filters"])
        q = case["query"]
        ids = resolve(q)
        record = {}
        invalid = False
        plan_replay_ms = None
        if args.mode == "oracle":
            plan = gold
        else:
            plan_path = cache / (case["id"] + ".json")
            if args.mode == "live" and not plan_path.exists():
                new_api_calls += 1
            plan_start = perf_counter()
            record = (
                case["responses"]["graph"]
                if args.mode == "regression"
                else cached_plan(plan_path, message(q, "graph"), model)
            )
            if args.mode == "cached":
                plan_replay_ms = 1000 * (perf_counter() - plan_start)
            try:
                plan = prune(q, decode(record["raw"], "graph"))
            except ValueError:
                invalid = True
        hold = not invalid and (
            ids is None or (args.mode != "oracle" and bool(clarify(q, plan)))
        )
        for arm in ("intentrag", "sequential", "blocked"):
            t = perf_counter()
            correct = False
            if invalid or hold:
                correct = hold and case["clarify"]
                item = {
                    "status": "invalid" if invalid else "clarify",
                    "calls": 0,
                    "wrong_execution": False,
                }
            else:
                selected = ids or list(index.catalog)
                trace = (
                    execute(index, selected, plan)
                    if arm == "intentrag"
                    else sequential(index, selected, plan, arm != "blocked")
                )
                s = scope(trace, case["targets"])
                assert s["rows"] <= 20
                correct = s["scope_ok"] and plan == gold and not case["clarify"]
                pairs = {(a, m) for a, ms in case["targets"].items() for m in ms}
                hits = {
                    (a, m)
                    for a, docs in trace["reviews"].items()
                    for m, i in docs
                    if (a, m) in pairs and (a, m, i) in examples
                }
                item = dict(
                    **s,
                    status="executed",
                    calls=trace["calls"],
                    wrong_execution=not correct,
                    evidence_pairs=len(hits),
                    trace=trace,
                )
            item.update(
                id=case["id"],
                arm=arm,
                joint_success=correct,
                requested_pairs=sum(map(len, case["targets"].values())),
                local_ms=1000 * (perf_counter() - t),
                plan_api_ms=record.get("ms"),
                plan_replay_ms=plan_replay_ms,
                usage=record.get("usage"),
                model=record.get("model"),
            )
            results.append(item)
        save(
            base / (args.mode + ("-stem" if args.stem else "") + "-results.json"),
            results,
        )
    summary = {}
    for arm in ("intentrag", "sequential", "blocked"):
        group = [r for r in results if r["arm"] == arm]
        summary[arm] = {
            k: sum(r.get(k, 0) for r in group)
            for k in (
                "joint_success",
                "scope_ok",
                "wrong_execution",
                "calls",
                "requested_pairs",
                "evidence_pairs",
                "off_target",
                "rows",
            )
        }
        summary[arm].update(
            invalid=sum(r["status"] == "invalid" for r in group),
            plan_requests=sum(r["model"] is not None for r in group),
            new_api_calls=0 if args.mode != "live" else new_api_calls,
            plan_replay_median_ms=median(r["plan_replay_ms"] for r in group)
            if args.mode == "cached"
            else None,
            first_api_median_ms=median(r["plan_api_ms"] for r in group)
            if group[0]["model"]
            else None,
            tokens={k: sum(r["usage"][k] for r in group) for k in ("input", "output")}
            if group[0]["model"]
            else None,
            clarify=sum(r["status"] == "clarify" for r in group),
            local_median_ms=median(r["local_ms"] for r in group),
        )
    save(base / (args.mode + ("-stem" if args.stem else "") + "-summary.json"), summary)


if __name__ == "__main__":
    main()
