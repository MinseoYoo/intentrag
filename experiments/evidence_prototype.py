"""Small offline behavior audit over the existing catalog and review snapshot."""

import argparse
import hashlib
import json
from pathlib import Path

from intentrag.evidence import Budget, EvidenceDiscovery, Intent
from intentrag.evidence.adapters import SnapshotRetrieval
from intentrag.revised import RevisedDiscovery

ROOT = Path(__file__).resolve().parents[1]


def demo_plans():
    query = (
        "연속 통화는 공시 최대치 기준 5.5시간 이상이어야 해. 착용감은 편하면 좋겠어."
    )
    official = {
        "id": "hours",
        "goal": "g",
        "entity": "product",
        "span": "5.5시간 이상",
        "meaning": "공시 최대 연속 통화 시간 하한",
        "role": "must",
        "evidence_type": "official",
        "attribute": "continuous_communication_hours",
        "operator": "ge",
        "value": 5.5,
    }
    experience = {
        "id": "comfort",
        "goal": "g",
        "entity": "product",
        "span": "착용감은 편하면 좋겠어",
        "meaning": "착용 시 편안함 선호",
        "role": "prefer",
        "evidence_type": "experience",
        "search": "comfortable wear hours hurt ears",
        "alternate_search": "ear pressure pain long wearing comfort",
        "dependencies": [{"requirement": "hours", "relation": "after"}],
    }
    base = {
        "query": query,
        "goals": [{"id": "g", "purpose": "긴 통화와 편안한 착용"}],
        "entities": [{"id": "product"}],
        "requirements": [official],
    }
    return {
        "simple": Intent.model_validate(base),
        "compound": Intent.model_validate(
            {**base, "requirements": [official, experience]}
        ),
        "component_unknown": Intent.model_validate(
            {
                "query": "케이스가 IPX4인 것만 추천해 줘.",
                "goals": [{"id": "g", "purpose": "케이스 방수 확인"}],
                "entities": [{"id": "case", "kind": "case"}],
                "requirements": [
                    {
                        "id": "water",
                        "goal": "g",
                        "entity": "case",
                        "span": "케이스가 IPX4",
                        "meaning": "케이스 방수",
                        "role": "must",
                        "evidence_type": "official",
                        "attribute": "water_resistance",
                        "operator": "eq",
                        "value": "IPX4",
                    }
                ],
            }
        ),
        "experience_unknown": Intent.model_validate(
            {
                **base,
                "requirements": [{**experience, "dependencies": [], "role": "must"}],
            }
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--plan",
        type=Path,
        help="Optional structured Intent JSON; no model interpretation",
    )
    args = parser.parse_args()
    # Always use a fresh output location; never overwrite prior experimental evidence.
    args.output.mkdir(parents=True, exist_ok=False)
    plans = (
        {"input": Intent.model_validate_json(args.plan.read_text())}
        if args.plan
        else demo_plans()
    )
    port = SnapshotRetrieval.from_root(args.root)
    engine = EvidenceDiscovery(port)
    budget = Budget(retrieval_calls=18, documents=54, seconds=30.0)
    report = {
        "kind": "engineering_validation",
        "interpretation": "hand-authored development plans",
        "semantic_evaluator": "disabled; retrieval relevance is not support",
        "cases": {},
    }
    for name, intent in plans.items():
        arms = {}
        for mode in ("structured", "dependency", "adaptive"):
            result = engine.run_plan(intent, mode=mode, budget=budget)
            (args.output / f"{name}-{mode}.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2) + "\n"
            )
            arms[mode] = {
                "usage": result["usage"],
                "stop_reason": result["stop_reason"],
                "status": [a["status"] for a in result["answers"]],
                "actions": [
                    {k: e["action"][k] for k in ("product", "requirement", "purpose")}
                    for e in result["trace"]
                ],
            }
        report["cases"][name] = arms
    if not args.plan:
        # Real legacy pipeline, same hand-authored official/experience semantics.
        # The stub deliberately supplies no semantic findings; this is behavior tracing.
        compound = plans["compound"]
        old_plan = {
            "goals": [
                {
                    "id": "g",
                    "purpose": compound.goals[0].purpose,
                    "requirements": [
                        {
                            "id": "hours",
                            "span": "5.5시간 이상",
                            "role": "must",
                            "attribute": "continuous_communication_hours",
                            "operator": "ge",
                            "value": 5.5,
                            "unit": "hour",
                        },
                        {
                            "id": "comfort",
                            "span": "착용감은 편하면 좋겠어",
                            "role": "prefer",
                            "attribute": "experience",
                            "operator": "eq",
                            "topic": "comfort",
                            "search": "comfortable wear hours hurt ears",
                        },
                    ],
                }
            ]
        }

        def complete(prompt):
            schema = json.loads(prompt)["output_schema"]
            return json.dumps(
                old_plan if schema["title"] == "PurchasePlan" else {"findings": []}
            )

        legacy = RevisedDiscovery(args.root, complete).run(compound.query)
        (args.output / "compound-legacy-revised.json").write_text(
            json.dumps(legacy, ensure_ascii=False, indent=2) + "\n"
        )
        report["legacy_note"] = (
            "Legacy uses a global BM25 call, batched fact lookup and a stub judgment; its counts are not comparable to per-cell retrieval calls."
        )
    sources = list((ROOT / "intentrag/evidence").glob("*.py")) + [
        Path(__file__),
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
    ]
    sources += sorted((ROOT / "docs/evidence-planning").glob("*.md"))
    sources += [
        ROOT / "tests/test_evidence_planning.py",
        ROOT / "intentrag/revised/workflow.py",
        ROOT / "intentrag/revised/contracts.py",
        ROOT / "intentrag/revised/catalog.py",
        ROOT / "intentrag/search.py",
    ]
    sources += [
        args.root / "data/prototype-v1/products.jsonl",
        args.root / "data/prototype-v1/official_facts.jsonl",
        args.root / "runs/full/reviews.jsonl",
    ]
    if args.plan:
        sources.append(args.plan)
    manifest = {
        "date": "2026-12-15 Asia/Seoul",
        "external_calls": 0,
        "budget": budget.model_dump(),
        "model": None,
        "sha256": {
            str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sources
        },
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (args.output / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        json.dumps(
            {
                name: {
                    mode: {
                        "calls": arm["usage"]["retrieval_calls"],
                        "docs": arm["usage"]["documents"],
                        "status": arm["status"],
                    }
                    for mode, arm in arms.items()
                }
                for name, arms in report["cases"].items()
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
