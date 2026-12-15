"""Two equivalent plan languages over frozen Sony catalog and BM25 rankings."""

import json
import re
from dataclasses import dataclass

from .search import allocate
from .sony import ASPECTS, matches, resolve
from .sony import RULES as LABELS

M, Y, Z = "multipoint", "listed_2021", "listed_2023"
A, B, D = "comfort", "retention", "connection"
RULES = (M, Y, Z)
CUES = {
    M: "멀티포인트|두 기기",
    Y: "2021",
    Z: "2023",
    A: "착용감|귀가 아|귀 통증",
    B: "운동|달리|뛸|빠짐",
    D: "연결 안정성|끊김|끊기",
}


@dataclass(frozen=True)
class Plan:
    rules: frozenset[str]
    aspects: frozenset[str]
    edges: frozenset[tuple[str, str]]


def prompt(q, kind):
    common = """소니 카탈로그와 후기 검색 계획을 JSON 하나로 작성한다.
사양 코드 multipoint(멀티포인트 명시), listed_2021 및 listed_2023(Amazon 최초 등록 연도).
후기 코드 comfort(착용감), retention(운동 중 고정력), connection(연결 안정성).
질문에 있는 모든 사양을 rules에 담는다. 각 후기 목적에는 그 목적의 상품 범위를 제한하는 사양만 연결한다. 여러 사양은 교집합. 조건과 무관한 목적은 필터 없이 유지한다. 모든 코드와 키는 큰따옴표 문자열이다.
"""
    syntax = {
        "graph": "키는 rules(사양 코드 배열), aspects(후기 코드 배열), edges([사양 코드,후기 코드] 쌍의 배열). 각 연결을 한 번씩 기록한다. 연결이 없으면 edges는 빈 배열.",
        "flat": "키는 rules(사양 코드 배열), filters(후기 코드를 키로, 그 목적의 사양 코드 배열을 값으로 갖는 객체). 각 목적을 한 번씩 기록한다. 연결이 없으면 해당 값은 빈 배열.",
    }
    return common + syntax[kind] + "\n질문 " + q


def codes(values, allowed):
    if (
        not isinstance(values, list)
        or not all(isinstance(x, str) and x in allowed for x in values)
        or len(set(values)) != len(values)
    ):
        raise ValueError("invalid codes")
    return frozenset(values)


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def parse(raw, kind):
    obj = json.loads(raw, object_pairs_hook=unique)
    fields = {"graph": {"rules", "aspects", "edges"}, "flat": {"rules", "filters"}}
    if not isinstance(obj, dict) or set(obj) != fields[kind]:
        raise ValueError("invalid fields")
    rules = codes(obj["rules"], RULES)
    if kind == "graph":
        aspects = codes(obj["aspects"], ASPECTS)
        pairs = obj["edges"]
        if not isinstance(pairs, list) or not all(
            isinstance(e, list)
            and len(e) == 2
            and all(isinstance(x, str) for x in e)
            and e[0] in rules
            and e[1] in aspects
            for e in pairs
        ):
            raise ValueError("dangling edge")
        edges = frozenset(map(tuple, pairs))
        if len(edges) != len(pairs):
            raise ValueError("duplicate edge")
    else:
        filters = obj["filters"]
        if not isinstance(filters, dict):
            raise ValueError("invalid filters")
        aspects = codes(list(filters), ASPECTS)
        edges = frozenset(
            (r, a) for a, values in filters.items() for r in codes(values, rules)
        )
    return Plan(rules, aspects, edges)


def clarify(q, plan):
    missing = [
        label
        for label, pattern in CUES.items()
        if re.search(pattern, q) and label not in plan.rules | plan.aspects
    ]
    if missing:
        names = {**ASPECTS, **LABELS, Z: "Amazon 최초 등록일이 2023년인"}
        return "다음 항목도 검색에 포함할까요? " + ", ".join(names[m] for m in missing)
    if not plan.aspects or re.search("또는|둘 중 하나|이거나", q):
        return "검색할 후기 목적과 적용할 조건을 각각 알려 주세요."
    return None


def execute(engine, ids, plan, blocked=False):
    if ids is None:
        raise ValueError("unresolved model")
    scope = set(ids or engine.catalog)
    hits = {r: {m for m in scope if matches(engine.catalog[m], r)} for r in plan.rules}
    reviews = {}
    for a in sorted(plan.aspects):
        targets = scope.copy()
        for r, b in plan.edges:
            if a == b and not blocked:
                targets &= hits[r]
        quota = 20 // len(plan.aspects)
        if targets:
            # Leave any indivisible remainder unused.
            top = allocate(
                engine.rankings[a], sorted(targets), quota - quota % len(targets)
            )
            reviews[a] = [(t["model"], t["line"]) for t in top]
        else:
            reviews[a] = []
    return {
        "catalog": {r: sorted(hits[r]) for r in sorted(hits)},
        "reviews": reviews,
        "calls": int(bool(hits)) + sum(bool(v) for v in reviews.values()),
    }


def run(engine, query, raw, kind="graph"):
    """Execute a planner response without reference labels."""
    try:
        plan = parse(raw, kind)
    except ValueError:
        return None, {
            "status": "invalid",
            "question": "어떤 상품 조건을 각 후기 목적에 적용할까요?",
        }
    ids = resolve(query)
    question = clarify(query, plan)
    if ids is None or question:
        return plan, {
            "status": "clarify",
            "question": question or "정확한 모델명을 알려 주세요.",
        }
    return plan, {"status": "executed", "trace": execute(engine, ids, plan)}


def prune(query, plan):
    keep = {k for k, pattern in CUES.items() if re.search(pattern, query)}
    return Plan(
        plan.rules & keep,
        plan.aspects & keep,
        frozenset((r, a) for r, a in plan.edges if r in keep and a in keep),
    )


def decode(raw, kind):
    if kind != "decompose":
        return parse(raw, kind)
    obj = json.loads(raw, object_pairs_hook=unique)
    if (
        not isinstance(obj, dict)
        or set(obj) != {"rules", "searches"}
        or not isinstance(obj["searches"], list)
    ):
        raise ValueError("bad decomposition")
    filters = {}
    for part in obj["searches"]:
        if (
            not isinstance(part, dict)
            or set(part) != {"aspect", "conditions"}
            or not isinstance(part["aspect"], str)
            or part["aspect"] in filters
        ):
            raise ValueError("bad subquery")
        filters[part["aspect"]] = part["conditions"]
    return parse(json.dumps({"rules": obj["rules"], "filters": filters}), "flat")


def message(q, k):
    if k != "decompose":
        return prompt(q, k)
    common = prompt(q, "flat").split("키는 rules")[0]
    return (
        common
        + "키는 rules(사양 코드 배열), searches(목적별 하위 질의 배열). 각 하위 질의는 aspect(후기 코드 하나), conditions(적용할 사양 코드 배열) 두 키로 작성한다. 각 후기 목적을 한 번씩 분해한다. 조건이 없으면 빈 배열.\n질문 "
        + q
    )
