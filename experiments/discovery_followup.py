"""Frozen synthetic follow-up and cached-plan mechanism audit."""

import argparse
import hashlib
import json
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from intentrag.discovery import Discovery

from .discovery_comparison import save
from .discovery_pilot import ROOT
from .llm import ApiModel, settings

XM, C5, LS = "sony.wf-1000xm4", "sony.wf-c500", "sony.wf-ls900n"
ALL = [XM, C5, LS]
SPECS = {XM: "src.xm4.specs", C5: "src.c500.specs", LS: "src.ls900n.specs"}
MULTI = {XM: "src.xm4.multipoint", LS: "src.ls900n.multipoint"}


def score(state, gold):
    picks = [p for a in state["answers"] for p in a["recommendations"]]
    status = gold["status"]
    if status != "ready":
        passed = (
            bool(state["answers"])
            and not picks
            and all(a["status"] == status for a in state["answers"])
        )
    else:
        supported = any(
            p["product"] in gold["allowed"]
            and set(gold["sources"].get(p["product"], [])).issubset(p["sources"])
            for p in picks
        )
        passed = (
            supported
            and 0 < len(picks) <= 2
            and all(p["product"] not in gold["forbidden"] for p in picks)
        )
    return bool(passed)


def audit(engine, source):
    """Change execution of the exact saved plans without changing model outputs."""
    records = []
    for path in sorted(source.glob("P*.json")):
        row = json.loads(path.read_text())
        item = {"id": row["id"], "family": row["family"], "methods": {}}
        for method in ("hints", "intentrag"):
            state = row[method].get("state", {})
            item["methods"][method] = {
                "error": row[method].get("error"),
                "eligible": [s["eligible"] for s in state.get("sections", [])],
                "evidence_ids": [
                    [r["source_id"] for r in s["reviews"]]
                    for s in state.get("sections", [])
                ],
                "picks": [
                    [p["product"] for p in a["recommendations"]]
                    for a in state.get("answers", [])
                ],
            }
        state = row["intentrag"].get("state", {})
        if "interpretation" in state:
            pools = {}
            for variant in ("original", "without_roles", "global_scope"):
                changed = deepcopy(state)
                goals = changed["interpretation"]["goals"]
                if variant == "without_roles":
                    for goal in goals:
                        for requirement in goal["requirements"]:
                            requirement["role"] = "verify"
                if variant == "global_scope":
                    shared = [deepcopy(r) for g in goals for r in g["requirements"]]
                    for goal in goals:
                        goal["requirements"] = shared
                try:
                    sections = engine.retrieve(changed)["sections"]
                    pools[variant] = [s["eligible"] for s in sections]
                except ValueError as error:
                    pools[variant] = {"error": str(error)}
            item["candidate_ablation"] = pools
        records.append(item)
    eligible_differences = sum(
        {p for group in r["methods"]["hints"]["eligible"] for p in group}
        != {p for group in r["methods"]["intentrag"]["eligible"] for p in group}
        for r in records
        if r["methods"]["hints"]["eligible"] and r["methods"]["intentrag"]["eligible"]
    )
    return {
        "records": records,
        "eligible_pool_differences": eligible_differences,
        "scope_ablation_changed": sum(
            r.get("candidate_ablation", {}).get("original")
            != r.get("candidate_ablation", {}).get("global_scope")
            for r in records
        ),
        "roles_ablation_changed": sum(
            r.get("candidate_ablation", {}).get("original")
            != r.get("candidate_ablation", {}).get("without_roles")
            for r in records
        ),
    }


def scope_controls(engine):
    """Oracle-plan execution control using official multipoint facts and two purposes."""
    requirement = {
        "span": "두 기기 동시 연결",
        "role": "must",
        "origin": "explicit",
        "meaning": "멀티포인트 지원",
        "predicate": "multipoint",
    }
    rows = []
    for mask in ((False, False), (True, False), (False, True), (True, True)):
        goals = [
            {
                "purpose": purpose,
                "search": query,
                "requirements": [deepcopy(requirement)] if scoped else [],
            }
            for purpose, query, scoped in zip(
                ("착용감", "연결 안정성"),
                ("comfortable hours", "connection stable"),
                mask,
            )
        ]
        state = {
            "query": "진단용 정답 계획",
            "method": "intentrag",
            "interpretation": {"goals": goals},
        }
        expected = [sorted([XM, LS] if scoped else ALL) for scoped in mask]
        scoped = [s["eligible"] for s in engine.retrieve(state)["sections"]]
        global_state = deepcopy(state)
        requirements = [r for g in goals for r in g["requirements"]]
        for goal in global_state["interpretation"]["goals"]:
            goal["requirements"] = deepcopy(requirements)
        global_pools = [
            s["eligible"] for s in engine.retrieve(global_state)["sections"]
        ]
        rows.append(
            {
                "mask": mask,
                "expected": expected,
                "scoped": scoped,
                "global_filter": global_pools,
                "scoped_pass": scoped == expected,
                "global_pass": global_pools == expected,
            }
        )
    return {
        "scoped_pass": sum(r["scoped_pass"] for r in rows),
        "global_pass": sum(r["global_pass"] for r in rows),
        "total": len(rows),
        "scope": "Oracle plans; candidate-set execution only",
        "records": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/discovery-followup")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--cache-from", type=Path)
    parser.add_argument("--replay-only", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    cases_path = ROOT / "experiments/discovery-followup-cases.json"
    cases = json.loads(cases_path.read_text())
    base, model_name, _ = settings()
    inputs = [
        cases_path,
        Path(__file__),
        ROOT / "intentrag/discovery.py",
        ROOT / "runs/full/reviews.jsonl",
    ]
    inputs += sorted((ROOT / "data/prototype-v1").glob("*.jsonl"))
    manifest = {
        "model": model_name,
        "endpoint": base.geturl(),
        "review_budget": 12,
        "token_cap": 4096,
        "methods": ["direct", "hints", "intentrag"],
        "provenance": "Researcher-authored synthetic stress test; not independent user evaluation",
        "direct_scope": "One LLM query rewrite followed by common retrieval and answer generation",
        "inputs": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in inputs
        },
    }
    previous = args.output / "manifest.json"
    if previous.exists() and json.loads(previous.read_text()) != manifest:
        raise ValueError("Inputs changed; use a fresh output directory")
    save(previous, manifest)

    def forbidden_call(prompt):
        raise RuntimeError("Audit cannot call a model")

    engine = Discovery(ROOT, forbidden_call)
    audit_result = audit(engine, ROOT / "runs/discovery-main-v3-corrected")
    save(args.output / "previous-audit.json", audit_result)
    save(args.output / "scope-controls.json", scope_controls(engine))
    if args.prepare_only:
        print(json.dumps({k: v for k, v in audit_result.items() if k != "records"}))
        return 0

    model = None if args.replay_only else ApiModel(max_completion_tokens=4096)
    call_dir = args.output / "calls"
    call_dir.mkdir(exist_ok=True)

    def complete(prompt):
        path = call_dir / (
            hashlib.sha256((model_name + prompt).encode()).hexdigest() + ".json"
        )
        if path.exists():
            return json.loads(path.read_text())["response"]
        if args.cache_from and (args.cache_from / "calls" / path.name).exists():
            record = json.loads((args.cache_from / "calls" / path.name).read_text())
            if record["prompt"] != prompt:
                raise ValueError("Cached prompt mismatch")
            save(path, record)
            return record["response"]
        if args.replay_only:
            raise RuntimeError("Missing cached response")
        start = perf_counter()
        response = model.complete(prompt, verbatim=True).text
        save(
            path,
            {
                "prompt": prompt,
                "response": response,
                "usage": model._usage,
                "seconds": perf_counter() - start,
            },
        )
        return response

    engine.complete = complete
    results = []
    for i, case in enumerate(cases):
        path = args.output / (case["id"] + ".json")
        result = (
            json.loads(path.read_text())
            if path.exists()
            else {"id": case["id"], "systems": {}}
        )
        methods = manifest["methods"]
        for method in methods[i % 3 :] + methods[: i % 3]:
            if method in result["systems"]:
                continue
            state = {"query": case["message"], "method": method}
            try:
                for step in (engine.interpret, engine.retrieve, engine.recommend):
                    state.update(step(state))
                outcome = {"state": state, "passed": score(state, case["gold"])}
            except OSError as error:
                save(
                    args.output / "connection.json",
                    {
                        "id": case["id"],
                        "method": method,
                        "error": str(error),
                        "status": "blocked",
                        "new_scores": len(results),
                    },
                )
                print(
                    f"Blocked at {case['id']} {method}: {type(error).__name__}",
                    flush=True,
                )
                return 2
            except (ValueError, RuntimeError) as error:
                outcome = {"state": state, "passed": False, "error": str(error)}
            result["systems"][method] = outcome
            save(path, result)
            print(case["id"], method, outcome["passed"], flush=True)
        results.append(result)
        summary = {
            m: {
                "passed": sum(r["systems"][m]["passed"] for r in results),
                "total": len(results),
                "errors": sum("error" in r["systems"][m] for r in results),
            }
            for m in methods
        }
        save(args.output / "results.json", {"summary": summary, "records": results})
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
