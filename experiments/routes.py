"""Deterministic two-source retrieval, with a shared structured answer renderer."""

import re
import time
from concurrent.futures import ThreadPoolExecutor

from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.selectors import EmbeddingSingleSelector
from llama_index.core.tools import ToolMetadata

ROUTES = ("unified", "catalog", "review", "parallel", "sequential")
TERMS = ("가격", "공식", "후기", "통화")


class Keywords(BaseEmbedding):
    def _get_text_embedding(self, text):
        return [float(term in text) for term in TERMS] + [0.01]

    def _get_query_embedding(self, query):
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query):
        return self._get_query_embedding(query)


def intent_route(catalog, review, ids, *, gate=False):
    if not review:
        return "catalog"
    if not catalog:
        return "review"
    return "parallel" if ids and not gate else "sequential"


def dispatch(route, ids, lookup, block=False, limit=2, single_limit=4, *, gate=False):
    """Keep explicit IDs even when the catalog-to-review edge is disabled."""
    if route not in ROUTES:
        raise ValueError(route)
    if route == "parallel":
        with ThreadPoolExecutor(2) as pool:
            trace = list(
                pool.map(lambda s: lookup(s, ids or None, limit), ("catalog", "review"))
            )
    elif route == "sequential":
        first = lookup("catalog", ids or None, limit)
        if gate and not first["docs"]:
            return [first]
        targets = None if gate and not block else (ids or None)
        if not targets and not block:
            targets = [d[1] for d in first["docs"]]
        trace = [first, lookup("review", targets, limit)]
    else:
        trace = [lookup(route, ids or None, single_limit)]
    return trace


class Engine:
    def __init__(self, products):
        self.products = products
        self.selector = EmbeddingSingleSelector(Keywords())
        self.tools = [
            ToolMetadata(name=n, description=d)
            for n, d in [
                ("catalog", "공식 가격"),
                ("review", "통화 후기"),
                ("parallel", "공식 가격 통화 후기"),
            ]
        ]

    def parse(self, q):
        cap = re.search(r"(\d+)만\s*원 이하", q)
        return {
            "ids": [p for p, *_ in self.products if p in q.split()],
            "feature": next((f for _, _, f, _ in self.products if f in q), None),
            "cap": int(cap[1]) * 10000 if cap else None,
            "cat": any(x in q for x in TERMS[:2]) or bool(cap) or "두 개" in q,
            "rev": any(x in q for x in TERMS[2:]),
            "count": 2 if "두 개" in q else None,
        }

    def plan(self, q, a, method):
        if method == "llama":
            return self.tools[self.selector.select(self.tools, q).ind].name
        if method != "intent":
            return method
        return intent_route(a["cat"], a["rev"], a["ids"])

    def run(self, q, method, block=False, frozen=None):
        start = time.perf_counter_ns()
        a = self.parse(q)
        route = frozen or self.plan(q, a, method)
        if route not in ROUTES:
            raise ValueError(route)
        ids = a["ids"]

        def lookup(source, targets, limit):
            docs = []
            for p, price, feat, opinion in self.products:
                if targets is not None and p not in targets:
                    continue
                if (
                    source != "review"
                    and (not a["feature"] or a["feature"] == feat)
                    and (a["cap"] is None or price <= a["cap"])
                ):
                    docs.append(("C" + p, p, price))
                if source != "catalog":
                    docs.append(("R" + p, p, opinion))
            if source == "unified":
                docs.sort(
                    key=lambda d: not (a["cat"] if d[0].startswith("C") else a["rev"])
                )
            return {"source": source, "ids": targets, "docs": docs[:limit]}

        trace = dispatch(route, ids, lookup, block)
        docs = [d for t in trace for d in t["docs"]]
        allowed = ids or [p for k, p, v in docs if k.startswith("C")][: a["count"]]
        answer = {
            k: v
            for k, p, v in docs
            if (not a["cat"] or p in allowed)
            and (a["cat"] if k.startswith("C") else a["rev"])
        }
        lines = []
        for p, *_ in self.products:
            values = [
                f"{label} {answer[k + p]}"
                for k, label in [("C", "가격"), ("R", "통화 후기")]
                if k + p in answer
            ]
            if values:
                lines.append(p + " " + ", ".join(values))
        return {
            "query": q,
            "method": method,
            "route": route,
            "args": a,
            "trace": trace,
            "answer": answer,
            "text": " / ".join(lines) or "확인 불가",
            "calls": len(trace),
            "llm_tokens": 0,
            "ms": (time.perf_counter_ns() - start) / 1e6,
        }


def grade(result, gold):
    expected = set(gold.split())
    found = {k for t in result["trace"] for k, p, _ in t["docs"] if k[1:] == p}
    got = set(result["answer"])
    backing = {k: v for t in result["trace"] for k, p, v in t["docs"] if k[1:] == p}
    ok = (
        got == expected
        and expected <= found
        and all(backing[k] == v for k, v in result["answer"].items())
    )
    result.update(
        success=int(ok),
        coverage=len(expected & found) / len(expected),
        error=None
        if ok
        else "source"
        if {k[0] for k in expected} - {k[0] for k in found}
        else "retrieval"
        if expected - found
        else "answer",
    )
    return result
