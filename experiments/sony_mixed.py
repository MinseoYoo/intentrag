"""Synthetic source and scope regression cases on frozen Sony data."""

import argparse
import json
from pathlib import Path

from intentrag.sony import C, L, X, resolve

from .routes import intent_route
from .sony_routes import ASPECTS, RULES, cached_plan, prepare

# query, catalog predicate, review aspect, conditional, explicit IDs (None: clarify), expected eligible models
CASES = [
    (
        "멀티포인트가 사양에 명시된 모델 목록만 알려 줘.",
        "multipoint",
        None,
        False,
        [],
        [X, L],
    ),
    (
        "Amazon에 2021년 최초 등록된 소니 이어폰은?",
        "listed_2021",
        None,
        False,
        [],
        [X, C],
    ),
    (
        "LinkBuds S가 Amazon에 2021년에 처음 등록됐어?",
        "listed_2021",
        None,
        False,
        [L],
        [],
    ),
    ("wf1000xm4의 장시간 착용감 후기를 찾아 줘.", None, "comfort", False, [X], [X]),
    (
        "링크버즈 S 운동할 때 빠지는지 후기를 알려 줘.",
        None,
        "retention",
        False,
        [L],
        [L],
    ),
    (
        "WF-C500 블루투스 연결 안정성 후기를 보여 줘.",
        None,
        "connection",
        False,
        [C],
        [C],
    ),
    (
        "WF-C500이 멀티포인트 명시 모델일 때만 착용감 후기를 보여 줘.",
        "multipoint",
        "comfort",
        True,
        [C],
        [],
    ),
    (
        "WF-C500과 WF-1000XM4 중 멀티포인트가 명시된 제품만 운동 중 이탈 후기를 찾아 줘.",
        "multipoint",
        "retention",
        True,
        [X, C],
        [X],
    ),
    (
        "2023년에 Amazon에 처음 등록된 모델을 찾아 연결 안정성 후기를 비교해 줘.",
        "listed_2023",
        "connection",
        True,
        [],
        [],
    ),
    (
        "LinkBuds S의 Amazon 최초 등록이 2021년인지 확인하고 연도와 무관하게 착용감 후기도 알려 줘.",
        "listed_2021",
        "comfort",
        False,
        [L],
        [],
    ),
    ("WF-1000의 착용감 후기를 찾아 줘.", None, "comfort", False, None, []),
    (
        "WF-C500과 WF-LS9의 운동 중 이탈 후기를 비교해 줘.",
        None,
        "retention",
        False,
        None,
        [],
    ),
]


def prompt(q, version=1):
    if version == 2:
        return f"""질문을 읽고 JSON 하나만 반환한다. 다음 목록은 질문의 조건이 아니라 출력 형식이다.
rule 허용값 [null, "multipoint", "listed_2021", "listed_2023"] 중 정확히 한 값. 객체, 배열, 복합식 금지.
질문에 멀티포인트가 나오면 multipoint, Amazon 최초 등록 2021년 확인이면 listed_2021, 최초 등록 2023년이면 listed_2023. 사양 언급이 없으면 null.
aspect 허용값 [null, "comfort", "retention", "connection"] 중 한 값. 후기 요청이 없으면 null. 착용감은 comfort, 운동 중 이탈은 retention, 연결 안정성은 connection.
gate는 조건을 통과한 제품만 후기 검색해야 하면 true, 나머지는 false.
route 허용값 ["catalog","review","parallel","sequential"] 중 하나. 각각 사양만, 후기만, 두 출처 독립 조회, 사양 결과에 의존하는 후기 조회.
rule, aspect, gate, route 네 키만 쓴다. 질문에 없는 조건을 붙이지 않는다.
질문 {q}"""
    return f"""소니 이어폰 검색 계획 JSON 객체 하나만 출력하라. 다음 네 키 모두 필수.
rule: 사양에 멀티포인트 명시 multipoint, Amazon 최초 등록 연도 listed_2021 또는 listed_2023, 사양 조회 불필요 시 null.
aspect: 후기 목적 comfort(착용감), retention(운동 중 이탈), connection(연결 안정성), 후기 불필요 시 null.
gate: 사양 조건을 통과한 제품에 한해서만 후기를 조회해야 하면 true, 나머지 false.
route: catalog(사양만), review(후기만), parallel(두 출처 독립 조회), sequential(사양 결과로 후기 조회).
질문 {q}"""


def collect(output, live, version=1):
    from .llm import ApiModel

    model = ApiModel() if live else None
    output.mkdir(exist_ok=True, parents=True)
    records = []
    for i, (q, *_) in enumerate(CASES):
        if resolve(q) is None:
            records.append(None)
        else:
            records.append(
                cached_plan(output / f"{i:02}.json", prompt(q, version), model)
            )
    if len({r["model"] for r in records if r}) != 1:
        raise ValueError("mixed models")
    return records


def parse(raw):
    p = json.loads(raw)
    if not isinstance(p, dict) or set(p) != {"rule", "aspect", "gate", "route"}:
        raise ValueError("invalid fields")
    rule, aspect, gate = p["rule"], p["aspect"], p["gate"]
    if (
        rule not in (*RULES, "listed_2023", None)
        or aspect not in (*ASPECTS, None)
        or not (rule or aspect)
        or type(gate) is not bool
        or (gate and not (rule and aspect))
        or p["route"] not in ("catalog", "review", "parallel", "sequential")
    ):
        raise ValueError("invalid plan")
    return p


def evaluate(engine, case, record):
    q, rule, aspect, conditional, explicit, eligible = case
    ids = resolve(q)
    result = {"query": q, "ids": ids, "expected": case[1:], "runs": {}}
    if ids is None:
        return dict(result, status="clarify", ok=explicit is None)
    result.update({k: v for k, v in record.items() if k != "raw"})
    try:
        p = parse(record["raw"])
    except ValueError:
        return dict(result, status="invalid", ok=False, rejected=record["raw"])
    result.update(plan=p, status="executed")
    cat, rev, gate = p["rule"], p["aspect"], p["gate"]
    routes = {
        "direct": p["route"],
        "intent": intent_route(cat, rev, ids, gate=gate),
        "fixed": "sequential",
        "pruned": "sequential" if cat and rev else "catalog" if cat else "review",
    }
    expected_reviews = (
        set(eligible if conditional else explicit or []) if aspect else set()
    )
    for name, route in routes.items():
        trace = engine.run(route, ids, cat, rev, gate=gate)
        steps = {t["source"]: t["docs"] for t in trace}
        found = {m for _, m, _ in steps.get("catalog", [])}
        docs = steps.get("review", [])
        models = {m for _, m, _ in docs}
        ok = (
            ids == explicit
            and rule == cat
            and aspect == rev
            and gate == conditional
            and (not rule or ("catalog" in steps and found == set(eligible)))
            and models == expected_reviews
            and not (conditional and not eligible and "review" in steps)
        )
        result["runs"][name] = {
            "route": route,
            "ok": ok,
            "calls": len(trace),
            "active_calls": len(trace) - int("review" in steps and not rev),
            "catalog": sorted(found),
            "reviews": sorted(models),
            "off_target": sum(m not in expected_reviews for _, m, _ in docs),
            "lines": [i for _, _, i in docs],
        }
    return result


def report(engine, records):
    from statistics import median

    data = [evaluate(engine, c, r) for c, r in zip(CASES, records, strict=True)]
    calls = [r for r in records if r]
    summary = {
        "api_calls": len(calls),
        "median_plan_ms": round(median(r["ms"] for r in calls), 3),
        "usage": {
            k: sum(r["usage"][k] for r in calls)
            if all(r["usage"][k] is not None for r in calls)
            else None
            for k in ("input", "output")
        },
    }
    for method in ("direct", "intent", "fixed", "pruned"):
        runs = [d["runs"].get(method, d) for d in data]
        summary[method] = {
            k: sum(r.get(k, 0) for r in runs)
            for k in ("ok", "calls", "active_calls", "off_target")
        }
    return {"summary": summary, "cases": data}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--version", type=int, choices=[1, 2], default=1)
    args = parser.parse_args()
    engine, _, _ = prepare(args.source)
    results = report(engine, collect(args.output, args.live, args.version))
    (args.output / "report.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    )
    print(results["summary"])
