"""Freeze paired compound tasks before collecting any model responses."""

import hashlib
import json
from pathlib import Path

from .compound import A, B, D, M, Plan, Y, Z, clarify, execute, parse, prompt, run
from .hypotheses import LIMITS, cases
from .sony_mixed import CASES, C, L, X, resolve
from .sony_routes import cached_plan, prepare, request

# Query, catalog nodes, expected per-purpose filters, independently specified model sets.
TASKS = [
    (
        "WF-1000XM4와 WF-C500 중 멀티포인트가 명시되고 Amazon 최초 등록이 2021년인 모델만 착용감과 연결 안정성 후기를 비교해 줘.",
        [M, Y],
        {A: [M, Y], D: [M, Y]},
        {A: [X], D: [X]},
    ),
    (
        "LinkBuds S와 WF-C500에서 2021년에 Amazon 최초 등록된 멀티포인트 명시 상품만 운동 중 빠짐 후기를 찾아 줘.",
        [M, Y],
        {B: [M, Y]},
        {B: []},
    ),
    (
        "WF-1000XM4와 LinkBuds S 중 2023년 Amazon 최초 등록과 멀티포인트 명시를 모두 충족하는 모델의 착용감과 운동 후기를 찾아 줘.",
        [M, Z],
        {A: [M, Z], B: [M, Z]},
        {A: [], B: []},
    ),
    (
        "WF-C500과 WF-1000XM4 둘 다 착용감은 보고 싶고 연결 안정성 후기는 멀티포인트 명시 제품으로 한정해 줘.",
        [M],
        {A: [], D: [M]},
        {A: [X, C], D: [X]},
    ),
    (
        "WF-C500과 WF-1000XM4의 연결 안정성은 둘 다, 착용감은 멀티포인트가 명시된 것만 후기를 보여 줘.",
        [M],
        {D: [], A: [M]},
        {D: [X, C], A: [X]},
    ),
    (
        "링크버즈 S와 WF-C500 중 Amazon 최초 등록이 2021년인 것만 운동 중 빠짐을 보고 연결 안정성 후기는 둘 다 찾아 줘.",
        [Y],
        {B: [Y], D: []},
        {B: [C], D: [C, L]},
    ),
    (
        "WF-C500과 LinkBuds S에서 멀티포인트 명시 제품은 착용감 후기를, 2021년 Amazon 최초 등록 모델은 운동 후기를 알려 줘.",
        [M, Y],
        {A: [M], B: [Y]},
        {A: [L], B: [C]},
    ),
    (
        "WF-C500과 LinkBuds S에서 2021년 Amazon 최초 등록 모델은 착용감 후기를, 멀티포인트 명시 제품은 운동 후기를 알려 줘.",
        [M, Y],
        {A: [Y], B: [M]},
        {A: [C], B: [L]},
    ),
    (
        "WF-1000XM4와 링크버즈 S 중 멀티포인트 명시 모델의 끊김 후기를 찾아 줘. 그중 Amazon 최초 등록이 2021년인 제품만 착용감도 알려 줘.",
        [M, Y],
        {D: [M], A: [M, Y]},
        {D: [X, L], A: [X]},
    ),
    (
        "WF-1000XM4와 WF-C500 중 Amazon 최초 등록이 2023년인 모델만 연결 안정성 후기를 보고 싶어. 운동 후기는 연도 무관하게 둘 다 보여 줘.",
        [Z],
        {D: [Z], B: []},
        {D: [], B: [X, C]},
    ),
    (
        "WF-C500과 링크버즈 S가 멀티포인트를 명시했는지 확인하고, 그 결과와 무관하게 두 모델 모두 착용감과 운동 중 빠짐 후기를 모아 줘.",
        [M],
        {A: [], B: []},
        {A: [C, L], B: [C, L]},
    ),
    (
        "WF-1000XM4와 LinkBuds S 각각 오래 끼면 귀가 아픈지와 블루투스 끊김이 잦은지 후기를 정리해 줘.",
        [],
        {A: [], D: []},
        {A: [X, L], D: [X, L]},
    ),
]


def reference(rules, filters):
    return Plan(
        frozenset(rules),
        frozenset(filters),
        frozenset((r, a) for a, rs in filters.items() for r in rs),
    )


def freeze(engine, prior):
    previous = (
        set(LIMITS) | {c[0] for c in cases() + CASES} | {request(c) for c in prior}
    )
    hashes = []
    for q, rules, filters, targets in TASKS:
        assert q not in previous
        previous.add(q)
        plan = reference(rules, filters)
        assert not clarify(q, plan)
        assert parse(json.dumps({"rules": rules, "filters": filters}), "flat") == plan
        assert (
            parse(
                json.dumps(
                    {
                        "rules": rules,
                        "aspects": list(filters),
                        "edges": list(plan.edges),
                    }
                ),
                "graph",
            )
            == plan
        )
        trace = execute(engine, resolve(q), plan)
        assert {a: {m for m, _ in docs} for a, docs in trace["reviews"].items()} == {
            a: set(ms) for a, ms in targets.items()
        }
        hashes.append(
            {
                k: hashlib.sha256(prompt(q, k).encode()).hexdigest()
                for k in ("graph", "flat")
            }
        )
    return {
        "tasks": TASKS,
        "hashes": hashes,
        "protocol": hashlib.sha256(Path("archive/plans/compound.md").read_bytes()).hexdigest(),
    }


def collect(folder, live=False):
    from .llm import ApiModel

    engine, _, prior = prepare(Path("runs/full/reviews.jsonl"))
    design = json.dumps(freeze(engine, prior), ensure_ascii=False, indent=2)
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / "design.json"
    if not path.exists():
        path.write_text(design)
    if path.read_text() != design:
        raise ValueError("design changed")
    model = ApiModel() if live else None
    records = []
    for i, (q, *_) in enumerate(TASKS):
        order = ("graph", "flat") if i % 2 == 0 else ("flat", "graph")
        records.append(
            {
                k: cached_plan(folder / f"{i:02}-{k}.json", prompt(q, k), model)
                for k in order
            }
        )
    if len({v["model"] for row in records for v in row.values()}) != 1:
        raise ValueError("model changed")
    return engine, records


def scope(trace, targets):
    actual = {(m, a) for a, docs in trace["reviews"].items() for m, _ in docs}
    expected = {(m, a) for a, models in targets.items() for m in models}
    return {
        "missing_pairs": sorted(expected - actual),
        "off_target": sum(
            (m, a) not in expected
            for a, docs in trace["reviews"].items()
            for m, _ in docs
        ),
        "rows": sum(map(len, trace["reviews"].values())),
        "scope_ok": actual == expected and set(trace["reviews"]) == set(targets),
    }


def grade(engine, task, kind, record):
    q, rules, filters, targets = task
    gold = reference(rules, filters)
    plan, outcome = run(engine, q, record["raw"], kind)
    result = {**record, **outcome, "ok": False}
    if plan is None:
        return result
    result.update(
        missing=sorted((gold.rules | gold.aspects) - (plan.rules | plan.aspects)),
        extra=sorted((plan.rules | plan.aspects) - (gold.rules | gold.aspects)),
        edges_ok=plan.edges == gold.edges,
    )
    if outcome["status"] != "executed":
        return result
    trace = outcome["trace"]
    blocked = execute(engine, resolve(q), plan, blocked=True)
    metrics = scope(trace, targets)
    result.update(
        **metrics,
        blocked=scope(blocked, targets),
        ok=plan == gold and metrics["scope_ok"],
    )
    return result


def report(engine, records):
    from statistics import median

    rows = [
        {k: grade(engine, t, k, v) for k, v in r.items()}
        for t, r in zip(TASKS, records, strict=True)
    ]
    summary = {}
    for k in ("graph", "flat"):
        group = [r[k] for r in rows]
        valid = [v for v in group if v["status"] != "invalid"]
        done = [v for v in group if v["status"] == "executed"]
        summary[k] = {
            "valid": len(valid),
            "executed": len(done),
            "omitted": sum(bool(v["missing"]) for v in valid),
            "extra": sum(bool(v["extra"]) for v in valid),
            "edges_ok": sum(v["edges_ok"] for v in valid),
            "ok": sum(v["ok"] for v in group),
            "calls": sum(v["trace"]["calls"] for v in done),
            "median_plan_ms": median(v["ms"] for v in group),
            "tokens": {
                key: sum(v["usage"][key] for v in group) for key in ("input", "output")
            },
        }
        for label, items in [
            ("normal", done),
            ("blocked", [v["blocked"] for v in done]),
        ]:
            summary[k][label] = {
                key: sum(v[key] for v in items)
                for key in ("scope_ok", "off_target", "rows")
            }
            summary[k][label]["missing_pairs"] = sum(
                len(v["missing_pairs"]) for v in items
            )
    summary["paired"] = {
        k: sum(r[k]["ok"] and not r[other]["ok"] for r in rows)
        for k, other in [("graph", "flat"), ("flat", "graph")]
    }
    return {"summary": summary, "cases": rows}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    result = report(*collect(args.folder, args.live))
    result["design"] = json.loads((args.folder / "design.json").read_text())
    (args.folder / "report.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(result["summary"])
