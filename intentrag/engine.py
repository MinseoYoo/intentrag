"""Sony review query engine with source-linked, extractive responses."""

from collections.abc import Callable
from typing import Literal

from llama_index.core.base.response.schema import Response
from llama_index.core.query_engine import CustomQueryEngine
from llama_index.core.schema import NodeWithScore, TextNode

from .plan import clarify, decode, execute, message, prune
from .search import BM25, QUERIES
from .sony import resolve


class ReviewIndex:
    def __init__(self, catalog, reviews, *, stem=False):
        self.catalog = catalog
        index = BM25(reviews, stem=stem)
        self.rankings = {a: index.rank(q) for a, q in QUERIES.items()}
        self.by_line = {row["line"]: row for row, _, _ in index.docs}


class IntentRAG(CustomQueryEngine):
    """complete receives a planning prompt and returns the JSON text."""

    index: ReviewIndex
    complete: Callable[[str], str]

    plan_format: Literal["graph", "flat", "decompose"] = "graph"

    def custom_query(self, query_str: str) -> Response:
        raw = self.complete(message(query_str, self.plan_format))
        try:
            plan = prune(query_str, decode(raw, self.plan_format))
        except ValueError:
            return Response(
                "검색 계획을 해석하지 못했습니다.", metadata={"status": "invalid"}
            )
        ids = resolve(query_str)
        question = clarify(query_str, plan)
        if ids is None or question:
            return Response(
                question or "정확한 모델명을 알려 주세요.",
                metadata={"status": "clarify"},
            )
        trace = execute(self.index, ids, plan)
        sources = []
        sections = []
        for aspect, hits in trace["reviews"].items():
            for model, line in hits:
                row = self.index.by_line[line]
                node = TextNode(
                    id_=row["rid"],
                    text=row["text"],
                    metadata={
                        "model": model,
                        "line": line,
                        "aspect": aspect,
                    },
                )
                sources.append(NodeWithScore(node=node))
                sections.append(f"[{len(sources)}] {model} ({aspect}) {node.text}")
            if not hits:
                sections.append(f"{aspect}: 해당 조건의 후기 근거가 없습니다.")
        return Response(
            "\n".join(sections),
            source_nodes=sources,
            metadata={
                "status": "executed",
                "plan": plan,
                "trace": trace,
            },
        )
