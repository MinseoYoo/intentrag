"""Synthetic paired challenge. Reference scopes are independent of catalog lookup."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.compound import A, B, D, M, Y, Z
from experiments.compound_run import TASKS
from experiments.hypotheses import LIMITS, cases
from experiments.sony_mixed import CASES, C, L, X, resolve
from experiments.sony_routes import REFERENCE, cached_plan, request
from intentrag.plan import message

KINDS = ("graph", "flat", "decompose")
GROUPS = ("single", "multiple", "conjunction", "scope", "implicit", "empty")
NAMES = {X: X, C: C, L: "LinkBuds S"}
WORDS = {A: "장시간 착용감", B: "운동 중 빠짐", D: "연결 안정성"}
INDIRECT = {
    A: "세 시간쯤 지나면 귓속이 욱신거리는지",
    B: "전력 질주해도 제자리에 남아 있는지",
    D: "지하철에서 음악이 자꾸 뚝뚝 멈추는지",
}
FACT = {M: {X, L}, Y: {X, C}, Z: set()}
RULE = {
    M: "멀티포인트 명시",
    Y: "Amazon 최초 등록 2021년",
    Z: "Amazon 최초 등록 2023년",
}
PROTOCOL = """Synthetic, 6 strata x 10 paired families x 2. 2048 completion token cap. One generation per query and format, shared v1 cue pruning and missing-cue guard, no semantic retries. Up to 20 review slots. Exact plan + exact purpose/model sets incl empty required for joint pass. Clarifications fail. Report scope separately. Necessity: compare gold scoped execution to no edges, global AND and best possible shared model set. Representation: graph vs flat vs per-purpose LLM decomposition, paired wins, losses, complete pairs. Remove validation, balanced allocation, model binding, decomposition and dependency edges separately. Disaggregate indirect phrasing. No claim of answer quality or independent users."""


def dataset():
    rows = []
    for group in GROUPS:
        for i in range(10):
            ids = [[C, L], [X, C], [X, L]][i % 3]
            r = [M, M, Y][i % 3]
            if group == "conjunction":
                ids = [[X, L], [X, C]][i % 2]
            x, y = [(A, B), (B, D), (D, A), (B, A), (D, B), (A, D)][i % 6]
            left, right = (NAMES[m] for m in ids)
            prefix = [
                f"{left} / {right} 두 모델에서 ",
                f"비교 대상은 {right}, {left}야. ",
                f"{left}와 {right} 사이에서 고민 중이야. ",
                f"{right}랑 {left} 중에서 ",
                f"이어폰 후보는 {left}, {right}. ",
                f"{right} 및 {left} 관련해서 ",
                f"{left}, {right} 사용자 얘기가 궁금해. ",
                f"{right} 대 {left} 비교야. ",
                f"구매 후보로 {left}와 {right}를 골랐어. ",
                f"소니 {right}, {left} 관련 질문이야. ",
            ][i]
            for j in range(2):
                a, b = (x, y) if j == 0 else (y, x)
                u, v = WORDS[a], WORDS[b]
                if group == "single":
                    body = f"{u} 하나만 사용 후기로 검토해 줘."
                    f = {a: []}
                elif group == "multiple":
                    body = f"{RULE[r]} 여부를 따로 확인하고, " + (
                        f"결과에 관계없이 둘 다 {u} 및 {v} 후기를 모아 줘."
                        if not j
                        else f"해당 모델에 한해서 {u} 및 {v} 후기를 모아 줘."
                    )
                    f = {x: [], y: []} if not j else {x: [r], y: [r]}
                elif group == "conjunction":
                    rule2 = Y if j == 0 else M
                    body = f"{RULE[M]}와 {RULE[Y]}을 모두 만족하면 {WORDS[x]}을, {RULE[rule2]}만 만족해도 {WORDS[y]}을 후기로 살펴봐 줘."
                    f = {x: [M, Y], y: [rule2]}
                elif group == "scope":
                    body = f"{u} 후기는 {RULE[r]} 조건을 걸고, {v} 후기는 그 조건을 풀어서 봐 줘."
                    f = {a: [r], b: []}
                elif group == "implicit":
                    body = f"{RULE[r]} 제품으로 한정해 {INDIRECT[a]} 알아봐 줘. {INDIRECT[b]} 부분은 두 모델 다 사용자 경험이 궁금해."
                    f = {a: [r], b: []}
                else:
                    body = f"{RULE[Z]} 조건에 맞아야 {u} 후기가 필요해. {v} 후기는 " + (
                        "연도와 상관없이 둘 다 확인해 줘."
                        if i % 2
                        else "같은 등록 조건을 적용해 줘."
                    )
                    f = {a: [Z], b: [] if i % 2 else [Z]}
                if group == "empty" and i % 2 == 0 and j:
                    body = f"{RULE[Z]}인 제품만 {u} 후기를 찾아 줘. 다른 목적은 없어."
                    f = {a: [Z]}
                rules = sorted(
                    {z for rr in f.values() for z in rr}
                    | ({r} if group == "multiple" else set())
                )
                targets = {
                    k: sorted(set(ids).intersection(*(FACT[z] for z in rr)))
                    for k, rr in f.items()
                }
                rows.append(
                    {
                        "group": group,
                        "family": f"{group}-{i}",
                        "query": prefix + body,
                        "rules": rules,
                        "filters": f,
                        "targets": targets,
                    }
                )
    return rows


def design():
    data = dataset()
    old = (
        set(LIMITS)
        | {c[0] for c in cases() + CASES + TASKS}
        | {request(c) for c in json.loads(REFERENCE.read_text())["cases"]}
    )
    for row in data:
        q = row["query"]
        if q in old or len(resolve(q) or []) != 2:
            raise ValueError(q)
        old.add(q)
        row["prompts"] = {
            k: hashlib.sha256(message(q, k).encode()).hexdigest() for k in KINDS
        }
    return {"protocol": PROTOCOL, "rows": data}


def collect(folder, live=False):
    from experiments.llm import ApiModel

    spec = design()
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "design.json"
    if not file.exists():
        file.write_text(json.dumps(spec, ensure_ascii=False, indent=2))
    if json.loads(file.read_text()) != spec:
        raise ValueError("design changed")

    def fetch(job):
        i, k = job
        return cached_plan(
            folder / f"{i:03}-{k}.json",
            message(spec["rows"][i]["query"], k),
            ApiModel(max_completion_tokens=2048) if live else None,
        )

    jobs = [
        (i, k)
        for i in range(len(spec["rows"]))
        for k in KINDS[i % 3 :] + KINDS[: i % 3]
    ]
    with ThreadPoolExecutor(6) as pool:
        replies = [fetch(jobs[0]), *pool.map(fetch, jobs[1:])]
    if len({d["model"] for d in replies}) != 1:
        raise ValueError("changed model")
    for (i, k), d in zip(jobs, replies, strict=True):
        spec["rows"][i].setdefault("responses", {})[k] = d
    return spec


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    data = collect(args.folder, args.live)
    (args.folder / "records.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2)
    )
