"""Paired pilot of the simplified hints adaptation and structured IntentRAG."""

import argparse
import hashlib
import json
import socket
from pathlib import Path
from time import perf_counter

from intentrag.discovery import Discovery

from .discovery_pilot import CASES, GOLD, ROOT
from .llm import ApiModel, settings


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(path)


def grade(state, family):
    answers = state["answers"]
    picks = [pick for answer in answers for pick in answer["recommendations"]]
    if family in GOLD:
        allowed = GOLD[family]
        hit = any(p["product"] in allowed for p in picks)
        violation = family != "longest" and any(
            p["product"] not in allowed for p in picks
        )
        grounded = any(
            p["product"] in allowed and allowed[p["product"]].issubset(p["sources"])
            for p in picks
        )
        passed = hit and grounded and not violation and len(picks) <= 2
        category = "eligible"
    else:
        category = (
            "no_match" if family in {"seven", "twelve"} else "insufficient_evidence"
        )
        passed = (
            bool(answers)
            and not picks
            and all(a["status"] == category for a in answers)
        )
        hit = violation = grounded = False
    return {
        "category": category,
        "passed": passed,
        "product_hit": hit,
        "forbidden_product": violation,
        "source_ids_sufficient": grounded,
    }


def summarize(records):
    output = {}
    for method in ("hints", "intentrag"):
        evaluated = [r[method] for r in records if "score" in r.get(method, {})]
        output[method] = {"evaluated": len(evaluated)}
        for category in ("eligible", "no_match", "insufficient_evidence"):
            scores = [
                r["score"] for r in evaluated if r["score"]["category"] == category
            ]
            output[method][category] = {
                "passed": sum(s["passed"] for s in scores),
                "total": len(scores),
            }
        output[method]["system_errors"] = sum(
            "error" in r.get(method, {}) for r in records
        )
    paired = [
        r
        for r in records
        if all("score" in r.get(m, {}) for m in ("hints", "intentrag"))
    ]
    output["paired"] = {
        "n": len(paired),
        "intentrag_wins": sum(
            r["intentrag"]["score"]["passed"] and not r["hints"]["score"]["passed"]
            for r in paired
        ),
        "hints_wins": sum(
            r["hints"]["score"]["passed"] and not r["intentrag"]["score"]["passed"]
            for r in paired
        ),
    }
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/discovery-main")
    parser.add_argument(
        "--replay-only",
        action="store_true",
        help="Use saved responses only; never call the model",
    )
    parser.add_argument(
        "--cache-from",
        type=Path,
        help="Reuse exact matching model prompts from an earlier run",
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    cases = json.loads(CASES.read_text())
    base, model_name, _ = settings()
    inputs = [
        CASES,
        ROOT / "intentrag/discovery.py",
        Path(__file__),
        ROOT / "experiments/discovery_pilot.py",
        ROOT / "runs/full/reviews.jsonl",
    ]
    inputs += list((ROOT / "data/prototype-v1").glob("*.jsonl"))
    manifest = {
        "model": model_name,
        "endpoint": base.geturl(),
        "inputs": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in inputs
        },
        "review_budget": 12,
        "token_cap": 4096,
        "scope": "16 synthetic development requests; simplified hints adaptation; source-ID proxy",
    }
    manifest_path = args.output / "manifest.json"
    if manifest_path.exists() and json.loads(manifest_path.read_text()) != manifest:
        raise ValueError("Changed experiment inputs; choose a fresh --output directory")
    save(manifest_path, manifest)
    try:
        if not args.replay_only:
            socket.getaddrinfo(base.hostname, base.port or 443)
    except OSError as error:
        save(
            args.output / "connection.json",
            {
                "status": "blocked",
                "error_type": type(error).__name__,
                "message": str(error),
                "model": model_name,
                "scored": 0,
            },
        )
        print(
            f"Model connection blocked: {type(error).__name__}. No new scores produced.",
            flush=True,
        )
        return 2
    model = None if args.replay_only else ApiModel(max_completion_tokens=4096)
    cache = args.output / "calls"
    cache.mkdir(exist_ok=True)
    active = {}

    def complete(prompt):
        path = cache / (digest(model_name + prompt) + ".json")
        if path.exists():
            record = json.loads(path.read_text())
        elif args.cache_from and (args.cache_from / "calls" / path.name).exists():
            record = json.loads((args.cache_from / "calls" / path.name).read_text())
            if record["prompt"] != prompt:
                raise ValueError("Cached prompt mismatch")
            save(path, record)
        else:
            if args.replay_only:
                raise RuntimeError("Missing saved response for this prompt")
            start = perf_counter()
            response = model.complete(prompt, verbatim=True).text
            record = {
                "prompt": prompt,
                "response": response,
                "usage": dict(model._usage),
                "seconds": perf_counter() - start,
            }
            save(path, record)
        active.setdefault("calls", []).append(path.name)
        return record["response"]

    engine = Discovery(ROOT, complete, review_budget=12)
    records = []
    for index, (case_id, family, query) in enumerate(cases):
        row_path = args.output / (case_id + ".json")
        row = (
            json.loads(row_path.read_text())
            if row_path.exists()
            else {"id": case_id, "family": family, "query": query}
        )
        for method in (
            ("hints", "intentrag") if index % 2 == 0 else ("intentrag", "hints")
        ):
            if "score" in row.get(method, {}):
                continue
            active.clear()
            state = {"query": query, "method": method}
            try:
                for step in (engine.interpret, engine.retrieve, engine.recommend):
                    state.update(step(state))
                row[method] = {
                    "state": state,
                    "score": grade(state, family),
                    "calls": active.get("calls", []),
                }
            except OSError as error:
                save(
                    args.output / "connection.json",
                    {
                        "status": "blocked",
                        "error_type": type(error).__name__,
                        "message": str(error),
                        "case": case_id,
                        "method": method,
                    },
                )
                save(row_path, row)
                print("Transport failure; resume with the same command.", flush=True)
                return 2
            except (ValueError, RuntimeError) as error:
                score = grade({"answers": []}, family)
                score["passed"] = False
                row[method] = {
                    "state": state,
                    "score": score,
                    "error": str(error),
                    "error_type": type(error).__name__,
                    "calls": active.get("calls", []),
                }
            save(row_path, row)
            print(
                f"{case_id} {method}: "
                + (
                    row[method]["error"]
                    if "error" in row[method]
                    else str(row[method]["score"]["passed"])
                ),
                flush=True,
            )
        records.append(row)
        save(
            args.output / "results.json",
            {"summary": summarize(records), "records": records},
        )
    print(json.dumps(summarize(records), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
