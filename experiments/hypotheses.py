"""Frozen synthetic pilot. Only query text reaches the unchanged v2 planner."""

import argparse
import hashlib
import json
from pathlib import Path

from .sony_mixed import CASES, C, L, X, prompt, resolve
from .sony_routes import cached_plan, prepare, request

# Each pair changes only whether the catalog constraint restricts reviews.
PAIRS = [
    (
        "WF-C500과 WF-1000XM4",
        "멀티포인트가 사양에 적힌",
        "연결이 자주 끊기는지",
        "multipoint",
        "connection",
        [X, C],
        [X],
    ),
    (
        "WF-C500과 LinkBuds S",
        "Amazon 최초 등록이 2021년인",
        "달리면 귀에서 빠지는지",
        "listed_2021",
        "retention",
        [C, L],
        [C],
    ),
    (
        "WF-1000XM4와 링크버즈 S",
        "Amazon 최초 등록이 2021년인",
        "블루투스가 안정적인지",
        "listed_2021",
        "connection",
        [X, L],
        [X],
    ),
    (
        "WF-C500과 LinkBuds S",
        "Amazon 최초 등록이 2023년인",
        "오래 끼면 아픈지",
        "listed_2023",
        "comfort",
        [C, L],
        [],
    ),
    (
        "WF-1000XM4와 WF-C500",
        "Amazon 최초 등록이 2023년인",
        "뛸 때 잘 고정되는지",
        "listed_2023",
        "retention",
        [X, C],
        [],
    ),
]
SINGLE = [
    (
        "사양표에서 멀티포인트란 말이 나오는지 WF-C500만 확인해 줘.",
        "multipoint",
        None,
        False,
        [C],
        [],
    ),
    (
        "WF1000XM4가 2021년에 Amazon에 처음 올라온 게 맞아?",
        "listed_2021",
        None,
        False,
        [X],
        [X],
    ),
    (
        "WF-C500으로 반나절 음악을 들으면 귀가 아플까? 사용 후기로 알아봐 줘.",
        None,
        "comfort",
        False,
        [C],
        [C],
    ),
    (
        "LinkBuds S가 지하철에서 연결이 끊긴다는 후기가 있는지 궁금해.",
        None,
        "connection",
        False,
        [L],
        [L],
    ),
]
LIMITS = [
    "Amazon 최초 등록이 2021년이고 사양에 멀티포인트도 적힌 모델만 장시간 착용 후기를 알려 줘.",
    "WF-C500 운동 중 이탈과 블루투스 연결 안정성 후기를 둘 다 찾아 줘.",
]
CRITERIA = """H1 paired gated cases: fewer out-of-scope review rows vs ID blocking without losing eligible model coverage. Report empty cohorts separately.
H2 same exact retrieved rows and correct scope: fewer source calls AND lower median planning plus search latency vs source-pruned sequential. Same API response per request. Report tokens, fixed sequential too.
H3 exact plan fields, ID scope and model coverage for seven unseen combinations and three familiar controls, vs direct and pruned. Five complete pairs required for full transfer. Unsupported multi-value requests require explicit clarification or full execution. No retries or tuning."""


def cases():
    result = []
    for names, condition, topic, rule, aspect, ids, eligible in PAIRS:
        for gate in (True, False):
            scope = "해당하는 제품만" if gate else "해당 여부와 관계없이 두 제품 모두"
            q = f"{names} 중 {condition} 제품을 확인해 줘. {scope} {topic} 후기도 찾아 줘."
            result.append((q, rule, aspect, gate, ids, eligible))
    return result + SINGLE


def freeze(engine, previous):
    data = cases()
    queries = [c[0] for c in data] + LIMITS
    old = {request(c) for c in previous} | {c[0] for c in CASES}
    assert len(set(queries)) == len(queries) and not old.intersection(queries)
    assert all(resolve(c[0]) == c[4] for c in data)

    def key(c):
        return (c[1], c[2], c[3], bool(c[4]))

    seen = {key(c) for c in CASES} | {
        (c["rule"], c["aspect"], c["kind"] == "dependent", c["kind"] == "independent")
        for c in previous
    }
    novel = [i for i, c in enumerate(data[:10]) if key(c) not in seen]
    assert novel == [0, 2, 4, 6, 7, 8, 9]
    return {
        "novel": novel,
        "criteria": CRITERIA,
        "cases": data,
        "limits": LIMITS,
        "prompts": [hashlib.sha256(prompt(q, 2).encode()).hexdigest() for q in queries],
    }


def collect(folder, live):
    from .llm import ApiModel

    engine, _, previous = prepare(Path("runs/full/reviews.jsonl"))
    spec = json.dumps(freeze(engine, previous), ensure_ascii=False, indent=2)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "design.json"
    if not path.exists():
        path.write_text(spec)
    if path.read_text() != spec:
        raise ValueError("design changed")
    model = ApiModel() if live else None
    records = [
        cached_plan(folder / f"{i:02}.json", prompt(q, 2), model)
        for i, q in enumerate([c[0] for c in cases()] + LIMITS)
    ]
    if len({r["model"] for r in records}) != 1:
        raise ValueError("mixed models")
    return records


class LiveRanks:
    def __init__(self, index):
        self.index = index

    def get(self, aspect, default):
        from .evidence_search import QUERIES

        return self.index.rank(QUERIES[aspect]) if aspect else default


def run(folder, live=False):
    from statistics import median
    from time import perf_counter

    from pilot.sony.audit import rows

    from .evidence_search import BM25
    from .sony_mixed import evaluate

    source = Path("runs/full/reviews.jsonl")
    records = collect(folder, live)
    engine, gold, _ = prepare(source)
    engine.rankings = LiveRanks(BM25(rows(source)))
    design = json.loads((folder / "design.json").read_text())
    results = []
    for i, (case, record) in enumerate(zip(cases(), records)):
        d = evaluate(engine, case, record)
        results.append(d)
        if not d["runs"]:
            continue
        p = d["plan"]
        if case[3]:
            trace = engine.run(
                d["runs"]["intent"]["route"],
                d["ids"],
                p["rule"],
                p["aspect"],
                gate=p["gate"],
                block=True,
            )
            docs = [doc for t in trace if t["source"] == "review" for doc in t["docs"]]
            d["runs"]["blocked"] = {
                "lines": [i for _, _, i in docs],
                "reviews": sorted({m for _, m, _ in docs}),
                "off_target": sum(m not in case[5] for _, m, _ in docs),
            }
        for r in d["runs"].values():
            r["known_hits"] = sum(
                (case[2], m, line) in gold
                for line in r["lines"]
                for m in (case[5] if case[3] else case[4])
            )
        methods = ["intent", "pruned", "fixed", "direct"]
        timings = {m: [] for m in methods}
        for j in range(4):
            for m in methods[j:] + methods[:j]:
                start = perf_counter()
                trace = engine.run(
                    d["runs"][m]["route"],
                    d["ids"],
                    p["rule"],
                    p["aspect"],
                    gate=p["gate"],
                )
                timings[m].append((perf_counter() - start) * 1000)
                assert [
                    line
                    for t in trace
                    if t["source"] == "review"
                    for _, _, line in t["docs"]
                ] == d["runs"][m]["lines"]
        for m in methods:
            d["runs"][m]["search_ms"] = round(median(timings[m]), 4)
    summary = {}
    for m in ("intent", "pruned", "fixed", "direct"):

        def ok(i, m=m):
            return results[i]["runs"].get(m, {}).get("ok", False)

        summary[m] = {
            "novel": sum(ok(i) for i in design["novel"]),
            "pairs": sum(ok(i) and ok(i + 1) for i in range(0, 10, 2)),
            "pass": sum(map(ok, range(len(results)))),
        }
        common = [
            d
            for d in results
            if d["runs"]
            and all(
                d["runs"][k]["ok"]
                and d["runs"][k]["lines"] == d["runs"]["intent"]["lines"]
                for k in ("intent", m)
            )
        ]
        if common:
            summary[m].update(n=len(common))
            for k in {m, "intent"}:
                summary[m][k] = {
                    "calls": sum(d["runs"][k]["calls"] for d in common),
                    "median_search_ms": median(
                        d["runs"][k]["search_ms"] for d in common
                    ),
                    "median_total_ms": median(
                        d["ms"] + d["runs"][k]["search_ms"] for d in common
                    ),
                }
    return {
        "design": design,
        "results": results,
        "limits": records[14:],
        "summary": summary,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    result = run(args.folder, args.live)
    (args.folder / "report.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )
    print(result["summary"])
