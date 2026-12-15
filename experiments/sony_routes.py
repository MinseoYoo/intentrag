"""Route synthetic development requests over frozen Sony catalog rows and real reviews."""

import csv
import hashlib
import json
import re
import time
from pathlib import Path

from pilot.sony.audit import rows

from .binding import ROOT, allocate
from .evidence_search import BM25, QUERIES
from .routes import dispatch, intent_route

REFERENCE = ROOT / "experiments/results/binding-dev.json"
from intentrag.sony import ASPECTS, RULES, matches


def request(case):
    feature = RULES[case["rule"]]
    aspect = ASPECTS[case["aspect"]]
    if case["kind"] == "independent":
        names = "와 ".join(case["catalog_ids"])
        return f"{names} 각각 {feature} 제품인지 확인하고, 두 제품의 {aspect} 관련 후기도 비교해 줘."
    return f"{feature} 소니 이어폰을 찾아 그 제품들의 {aspect} 관련 후기를 비교해 줘."


class Sony:
    def __init__(self, catalog, reviews):
        self.catalog = catalog
        index = BM25(reviews)
        self.rankings = {a: index.rank(q) for a, q in QUERIES.items()}

    def run(self, route, ids, rule, aspect, block=False, balanced=False, *, gate=False):
        def lookup(source, targets, limit):
            if source == "catalog":
                docs = [
                    ("catalog", m, v["line"])
                    for m, v in sorted(self.catalog.items())
                    if (targets is None or m in targets) and (matches(v, rule))
                ][:limit]
            else:
                ranked = self.rankings.get(aspect, [])
                if balanced and targets:
                    top = allocate(ranked, targets, limit)
                else:
                    top = [
                        r for r in ranked if targets is None or r["model"] in targets
                    ][:limit]
                docs = [("review", r["model"], r["line"]) for r in top]
            return {"source": source, "ids": targets, "docs": docs}

        if (
            route not in ("catalog", "review", "parallel", "sequential")
            or rule not in (*RULES, "listed_2023", None)
            or aspect not in (*ASPECTS, None)
        ):
            raise ValueError("unsupported Sony plan")
        return dispatch(route, ids, lookup, block, 20, 20, gate=gate)


def score(trace, case, gold):
    allowed = case["catalog_ids"]
    steps = {t["source"]: t for t in trace}
    docs = steps.get("review", {}).get("docs", [])
    return {
        "catalog_ids": [m for _, m, _ in steps.get("catalog", {}).get("docs", [])],
        "review_ids": steps.get("review", {}).get("ids") or [],
        "ranked_lines": [i for _, _, i in docs],
        "known_hits": [
            i for _, m, i in docs if m in allowed and (case["aspect"], m, i) in gold
        ],
        "off_target": sum(m not in allowed for _, m, _ in docs),
        "represented": sorted({m for _, m, _ in docs} & set(allowed)),
    }


def prepare(source):
    ref = json.loads(REFERENCE.read_text())
    if hashlib.sha256(source.read_bytes()).hexdigest() != ref["reviews_sha256"]:
        raise ValueError("changed review snapshot")
    engine = Sony(ref["catalog"], rows(source))
    with (ROOT / "pilot/sony/aspect_examples.csv").open() as f:
        gold = {(r["aspect"], r["model"], int(r["line"])) for r in csv.DictReader(f)}
    for key in ("cases", "ten_per_model"):
        for c in ref[key]:
            ids = c["catalog_ids"] if c["kind"] == "independent" else []
            trace = engine.run(
                "parallel" if ids else "sequential",
                ids,
                c["rule"],
                c["aspect"],
                not c["transmit"],
                key == "ten_per_model",
            )
            for field, value in score(trace, c, gold).items():
                if value != c[field]:
                    raise ValueError((key, c["rule"], c["aspect"], c["kind"], field))
    return engine, gold, [c for c in ref["cases"] if c["transmit"]]


def prompt(q, models):
    return f"""소니 상품 비교 요청의 검색 계획을 JSON 객체 하나로 반환하라.
상품 목록 {json.dumps(sorted(models))}
rule은 multipoint 또는 listed_2021(최초 등록 연도).
aspect는 comfort(착용감), retention(운동 중 이탈), connection(연결 안정성) 중 하나.
ids는 질문에 직접 적힌 모델명만 담은 배열. 추측 금지.
route는 catalog(사양), review(후기), parallel(두 출처 독립 조회), sequential(사양 검색 결과로 후기 검색) 중 하나.
키는 rule, aspect, ids, route 네 개만 사용하라.
질문 {q}"""


def parse(raw, models):
    plan = json.loads(raw)
    if not isinstance(plan, dict) or set(plan) != {"ids", "rule", "aspect", "route"}:
        raise ValueError("invalid fields")
    ids = plan["ids"]
    if (
        not isinstance(ids, list)
        or not all(isinstance(m, str) and m in models for m in ids)
        or len(ids) != len(set(ids))
        or plan["route"] not in ("parallel", "sequential", "catalog", "review")
        or plan["rule"] not in tuple(RULES)
        or plan["aspect"] not in tuple(ASPECTS)
    ):
        raise ValueError("invalid plan")
    return plan


def grounded_ids(query, ids):
    return [
        m
        for m in ids
        if re.search(
            r"(?<![A-Za-z0-9-])" + re.escape(m) + r"(?![A-Za-z0-9-])",
            query,
            re.IGNORECASE | re.ASCII,
        )
    ]


def compare(engine, gold, case, plan):
    out = {}
    ids = plan["ids"]
    inferred = intent_route(True, True, ids)
    for name, route in [
        ("direct", plan["route"]),
        ("intent", inferred),
        ("blocked", inferred),
        ("parallel", "parallel"),
        ("sequential", "sequential"),
    ]:
        trace = engine.run(
            route, ids, plan["rule"], plan["aspect"], block=name == "blocked"
        )
        out[name] = {"route": route, "calls": len(trace), **score(trace, case, gold)}
    return out


def cached_plan(cache, message, model):
    digest = hashlib.sha256(message.encode()).hexdigest()
    if not cache.exists():
        if model is None:
            raise FileNotFoundError(cache)
        start = time.perf_counter()
        raw = model.complete(message).text
        record = {
            "prompt_sha256": digest,
            "model": model.metadata.model_name,
            "raw": raw,
            "usage": model._usage,
            "ms": round((time.perf_counter() - start) * 1000, 2),
        }
        with cache.open("x") as f:
            json.dump(record, f, ensure_ascii=False)
    record = json.loads(cache.read_text())
    if record["prompt_sha256"] != digest or (
        model and record["model"] != model.metadata.model_name
    ):
        raise ValueError("incompatible response cache")
    return record


def evaluate(source, output, live=False):
    from .llm import ApiModel

    engine, gold, cases = prepare(source)
    model = ApiModel() if live else None
    output.mkdir(exist_ok=True, parents=True)
    results = []
    for i, case in enumerate(cases):
        q = request(case)
        message = prompt(q, engine.catalog)
        record = cached_plan(output / f"{i:02}.json", message, model)
        row = {
            "query": q,
            "kind": case["kind"],
            "rule": case["rule"],
            "aspect": case["aspect"],
            **{k: v for k, v in record.items() if k != "raw"},
        }
        try:
            plan = parse(record["raw"], engine.catalog)
        except ValueError:
            row["error"] = "invalid plan"
        else:
            row["plan"] = plan
            row["runs"] = compare(engine, gold, case, plan)
            verified = grounded_ids(q, plan["ids"])
            row["verified_ids"] = verified
            row["verified_runs"] = compare(engine, gold, case, dict(plan, ids=verified))
        results.append(row)
    if len({r["model"] for r in results}) != 1:
        raise ValueError("mixed models")
    (output / "report.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    evaluate(args.source, args.output, args.live)
