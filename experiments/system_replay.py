"""Compare planning strategies through the same public query engine."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter

from intentrag import IntentRAG, ReviewIndex
from pilot.sony.audit import rows

from .compound_run import reference, scope
from .llm import ApiModel
from .sony_routes import cached_plan

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments/results"


def compare(cases, index, cache=None):
    kinds = ("graph", "flat", "decompose")
    summary = {kind: Counter() for kind in kinds}
    durations = {kind: [] for kind in kinds}
    model = ApiModel(max_completion_tokens=2048) if cache is not None else None
    records = []
    for i, row in enumerate(cases):
        expected = reference(row["rules"], row["filters"])
        item = {"query": row["query"], "systems": {}}
        for kind in kinds[i % 3 :] + kinds[: i % 3]:
            archived = (row.get("responses") or {}).get(kind)
            path = cache / f"{i:04}-{kind}.json" if cache is not None else None
            if archived is None and path is None:
                raise ValueError("case lacks archived plans, pass --live-cache")
            planner_records = []

            def complete(prompt, archived=archived, path=path, records=planner_records):
                record = archived if path is None else cached_plan(path, prompt, model)
                records.append(record)
                return record["raw"]

            engine = IntentRAG(index=index, complete=complete, plan_format=kind)
            start = perf_counter()
            answer = engine.query(row["query"])
            elapsed = (perf_counter() - start) * 1000
            durations[kind].append(elapsed)
            status = answer.metadata["status"]
            counts = summary[kind]
            counts[status] += 1
            result = {"status": status, "answer": answer.response, "sources": []}
            result["planner"] = {
                k: v for k, v in planner_records[0].items() if k != "raw"
            }
            if status == "executed":
                trace = answer.metadata["trace"]
                metrics = scope(trace, row["targets"])
                joint = metrics["scope_ok"] and answer.metadata["plan"] == expected
                counts["joint_success"] += joint
                counts["scope_errors"] += not metrics["scope_ok"]
                counts["search_calls"] += trace["calls"]
                result.update(metrics, joint_success=joint)
                for source in answer.source_nodes:
                    original = index.by_line[source.metadata["line"]]
                    if (
                        source.text != original["text"]
                        or source.metadata["model"] != original["model"]
                    ):
                        raise ValueError("source does not match the review")
                    result["sources"].append(
                        {**source.metadata, "rid": original["rid"]}
                    )
            item["systems"][kind] = result
        records.append(item)
    return {
        "questions": len(cases),
        "planning": "api_with_cache" if model is not None else "archived",
        "summary": {
            kind: dict(counts, median_query_ms=round(median(durations[kind]), 3))
            for kind, counts in summary.items()
        },
        "records": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=RESULTS / "p0-records.json")
    parser.add_argument(
        "--live-cache", type=Path, help="call configured API and cache each plan"
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text())["rows"]
    if not cases:
        parser.error("no cases supplied")
    catalog = json.loads((RESULTS / "binding-dev.json").read_text())
    reviews = ROOT / "runs/full/reviews.jsonl"
    if hashlib.sha256(reviews.read_bytes()).hexdigest() != catalog["reviews_sha256"]:
        raise ValueError("changed review snapshot")
    if args.live_cache is not None:
        args.live_cache.mkdir(parents=True, exist_ok=True)
    report = compare(
        cases, ReviewIndex(catalog["catalog"], rows(reviews)), args.live_cache
    )
    if args.output is not None:
        with args.output.open("x") as out:
            json.dump(report, out, ensure_ascii=False, indent=2)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
