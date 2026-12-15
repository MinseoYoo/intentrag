"""Conservative clause evidence for supported Korean shopping requests."""

import re

from .compound import CUES, A, B, D, M, Plan, Y, Z

PATTERNS = {
    **CUES,
    A: CUES[A] + "|귓|눌리|압박|아프|아픈",
    B: CUES[B] + "|질주|고정|벗어나|흘러내|이탈",
    D: CUES[D] + "|재생음|블루투스|음악이|음이 끊",
}
FREE = re.compile("둘 다|두 모델 모두|두 기종 모두|무관|관계없이|조건을 풀")
LIMIT = re.compile("한정|한해서|제품만|모델만|조건을 걸|좁혀|대상으로")
LABEL = {A: "착용감", B: "운동 중 고정력", D: "연결 안정성"}


def grounded(query, plan):
    clauses = [
        s.strip()
        for s in re.split(r"[.!?;\n]|[,，](?=\s*(?:반면|그리고))", query)
        if s.strip()
    ]
    evidence = {}
    edges = set()
    rules = {r for r in (M, Y, Z) if re.search(PATTERNS[r], query)}
    for clause in clauses:
        purposes = {a for a in LABEL if re.search(PATTERNS[a], clause)}
        local = {r for r in rules if re.search(PATTERNS[r], clause)}
        if not purposes:
            if re.search("후기|궁금|살펴|알려|경험", clause):
                return None, evidence, f"‘{clause}’에서 확인할 사용 경험은 무엇인가요?"
            continue
        for a in purposes:
            evidence.setdefault(a, []).append(clause)
        if FREE.search(clause) and LIMIT.search(clause):
            return None, evidence, f"‘{clause}’에서 조건을 어느 목적에 적용할까요?"
        if local and not FREE.search(clause):
            if not LIMIT.search(clause):
                return None, evidence, f"‘{clause}’의 상품 조건을 후기에도 적용할까요?"
            edges.update((r, a) for r in local for a in purposes)
        elif LIMIT.search(clause):
            return None, evidence, f"‘{clause}’에 적용할 상품 조건은 무엇인가요?"
    if not evidence or not set(evidence) <= plan.aspects:
        missing = set(evidence) - plan.aspects
        return (
            None,
            evidence,
            "확인할 후기 목적을 알려 주세요."
            if not missing
            else f"{', '.join(LABEL[a] for a in sorted(missing))} 후기도 포함할까요?",
        )
    if (
        not rules <= plan.rules
        or (plan.edges & {(r, a) for r in rules for a in evidence}) != edges
    ):
        return (
            None,
            evidence,
            "상품 조건을 적용할 후기 목적은 어느 것인가요? "
            + ", ".join(LABEL[a] for a in sorted(evidence)),
        )
    return Plan(frozenset(rules), frozenset(evidence), frozenset(edges)), evidence, None
