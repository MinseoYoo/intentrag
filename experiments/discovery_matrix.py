"""Budget, catalogue-size and plan-ablation matrix using frozen model plans."""

import argparse
import hashlib
import json
from copy import deepcopy
from pathlib import Path
from time import perf_counter

from intentrag.discovery import Discovery
from intentrag.search import BM25

from .discovery_comparison import save
from .discovery_pilot import ROOT
from .llm import ApiModel, settings

SOURCE = ROOT / "runs/discovery-followup-v3"
CASES = ROOT / "experiments/discovery-followup-cases.json"
EXPANSION = ROOT / "data/catalog-expansion/products-and-facts.json"


class BudgetDiscovery(Discovery):
    def __init__(self, root, complete, size, budget):
        super().__init__(root, complete)
        self.source_budget = budget
        for row in json.loads(EXPANSION.read_text())[: size - 3]:
            self.products[row["product"]["product_id"]] = row["product"]
            self.facts.append(row["fact"])

    def section(self, purpose, queries, requirements, limit):
        section = super().section(purpose, queries, requirements, limit)
        # Rank actual source passages under a joint cap. Full catalogue facts
        # remain available to deterministic filters, but never reach the generator.
        documents = [
            {
                "rid": "fact:" + row["source_id"],
                "text": json.dumps(row, ensure_ascii=False),
                "kind": "fact",
                "row": row,
            }
            for row in section["facts"]
        ]
        documents += [
            {
                "rid": "review:" + row["source_id"],
                "text": row["text"],
                "kind": "review",
                "row": row,
            }
            for row in section["reviews"]
        ]
        ranked = BM25(documents).rank(" ".join(queries))[:limit]
        section["facts"] = [d["row"] for d in ranked if d["kind"] == "fact"]
        section["reviews"] = [d["row"] for d in ranked if d["kind"] == "review"]
        return section

    def bounded_retrieve(self, state):
        # Existing retrieve divides this cap over independent goals.
        self.budget = self.source_budget
        return self.retrieve(state)


def gold(case, engine):
    number = int(case["id"][1:])
    products = set(engine.products)
    supported = {
        f["product_id"]
        for f in engine.facts
        if f.get("facts", {}).get("multipoint") is True
    }
    hours = {
        f["product_id"]: max(f["facts"]["continuous_communication_hours"].values())
        for f in engine.facts
        if "continuous_communication_hours" in f.get("facts", {})
    }
    allowed = products
    if number in (1, 7):
        allowed = {p for p in products if hours[p] == max(hours.values())}
    elif number in (3, 8):
        allowed = {p for p in products if hours[p] >= 5}
    elif number == 4:
        allowed = supported
    elif number == 5:
        allowed = {p for p in products if hours[p] <= 5}
    elif number == 6:
        allowed = {p for p in supported if hours[p] <= 5}
    elif number == 9:
        allowed = {p for p in supported if hours[p] >= 5}
    elif number == 10:
        allowed = {p for p in products if hours[p] >= 8}
    elif number == 11:
        allowed = set()
    return allowed


def coverage(case, engine, sections):
    number = int(case["id"][1:])
    fields = {2: ["water_resistance"], 4: ["multipoint"], 12: ["water_resistance"]}.get(
        number, ["continuous_communication_hours"]
    )
    if number in (6, 9):
        fields += ["multipoint"]
    allowed = gold(case, engine)
    seen = {}
    for section in sections:
        for fact in section["facts"]:
            seen.setdefault(fact["product_id"], set()).update(fact.get("facts", {}))
    if not allowed:
        return None
    needed = set(fields)
    return any(needed.issubset(seen.get(pid, set())) for pid in allowed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/discovery-matrix")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Generate recommendations from budgeted evidence",
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    cases = json.loads(CASES.read_text())
    _base, model_name, _ = settings()
    files = [
        Path(__file__),
        CASES,
        EXPANSION,
        ROOT / "intentrag/discovery.py",
        ROOT / "runs/full/reviews.jsonl",
    ]
    files += sorted((SOURCE / "calls").glob("*.json"))
    files += sorted((ROOT / "data/prototype-v1").glob("*.jsonl"))
    manifest = {
        "model": model_name,
        "sizes": [3, 4, 6],
        "source_budgets": [2, 6, 12],
        "variants": ["full", "without_roles", "global_scope"],
        "frozen_ranking": "Original candidate order; new IDs appended. Interpretation and ranker held fixed.",
        "source_cap": "Count of official source records plus review passages; not equal tokens",
        "without_roles_rule": "Change role to verify; retain original request text",
        "labels": "Researcher spec-derived; no human review labels",
        "inputs": {
            str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files
        },
    }
    path = args.output / "manifest.json"
    if path.exists() and json.loads(path.read_text()) != manifest:
        raise ValueError("Changed inputs; choose a fresh output directory")
    save(path, manifest)
    cache = args.output / "calls"
    cache.mkdir(exist_ok=True)
    model = ApiModel(max_completion_tokens=4096) if args.live else None

    def complete(prompt):
        path = cache / (
            hashlib.sha256((model_name + prompt).encode()).hexdigest() + ".json"
        )
        if path.exists():
            return json.loads(path.read_text())["response"]
        if not model:
            raise RuntimeError("No model calls allowed in retrieval audit")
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

    records = []
    blocked = None
    completed_path = args.output / "completed.json"
    completed = (
        json.loads(completed_path.read_text()) if completed_path.exists() else {}
    )
    for size in manifest["sizes"]:
        engine = BudgetDiscovery(ROOT, complete, size, 12)
        for budget in manifest["source_budgets"]:
            engine.source_budget = budget
            for case in cases:
                saved = json.loads((SOURCE / (case["id"] + ".json")).read_text())
                for method in ("direct", "hints", "intentrag"):
                    variants = (
                        manifest["variants"] if method == "intentrag" else ["full"]
                    )
                    for variant in variants:
                        state = deepcopy(saved["systems"][method]["state"])
                        state.pop("answers", None)
                        if method == "intentrag":
                            goals = state["interpretation"]["goals"]
                            if variant == "without_roles":
                                for goal in goals:
                                    for requirement in goal["requirements"]:
                                        requirement["role"] = "verify"
                            if variant == "global_scope":
                                shared = [r for g in goals for r in g["requirements"]]
                                for goal in goals:
                                    goal["requirements"] = deepcopy(shared)

                        frozen_order = state.get("sections", [{}])[0].get(
                            "eligible", []
                        )

                        # Hints may rerank products. Reuse that method's frozen
                        # reranking response solely to avoid new retrieval-stage calls.
                        def cached_order(prompt, frozen_order=frozen_order):
                            request = json.loads(prompt)
                            if request["output_schema"]["title"] == "Order":
                                ids = request["inputs"][-1]
                                order = [pid for pid in frozen_order if pid in ids]
                                order += [pid for pid in ids if pid not in order]
                                return json.dumps({"ids": order})
                            return complete(prompt)

                        engine.complete = cached_order
                        state.update(engine.bounded_retrieve(state))
                        engine.complete = complete
                        cell = {
                            "id": case["id"],
                            "size": size,
                            "budget": budget,
                            "method": method,
                            "variant": variant,
                            "coverage": coverage(case, engine, state["sections"]),
                            "sources": sum(
                                len(s["facts"]) + len(s["reviews"])
                                for s in state["sections"]
                            ),
                            "state": state,
                        }
                        assert cell["sources"] <= budget
                        key = f"{size}-{budget}-{case['id']}-{method}-{variant}"
                        if key in completed:
                            cell.update(completed[key])
                        elif args.live and blocked is None:
                            try:
                                state.update(engine.recommend(state))
                                answers = state["answers"]
                                picks = [
                                    p for a in answers for p in a["recommendations"]
                                ]
                                allowed = gold(case, engine)
                                if allowed:
                                    passed = 0 < len(picks) <= 2 and any(
                                        p["product"] in allowed for p in picks
                                    )
                                    # Longest-call requests permit an inferior second choice.
                                    if int(case["id"][1:]) not in (1, 7):
                                        passed = passed and all(
                                            p["product"] in allowed for p in picks
                                        )
                                else:
                                    status = (
                                        "no_match"
                                        if case["id"] == "F10"
                                        else "insufficient_evidence"
                                    )
                                    passed = not picks and all(
                                        a["status"] == status for a in answers
                                    )
                                cell["recommendation"] = answers
                                cell["recommendation_pass"] = bool(passed)
                                cell["grading"] = (
                                    "Product/status proxy; reason entailment pending human review"
                                )
                            except OSError as error:
                                blocked = {
                                    "error": str(error),
                                    "cell": {
                                        k: v for k, v in cell.items() if k != "state"
                                    },
                                }
                                save(args.output / "connection.json", blocked)
                            except (ValueError, RuntimeError) as error:
                                cell["error"] = str(error)
                                cell["recommendation_pass"] = False
                            if "recommendation_pass" in cell:
                                completed[key] = {
                                    k: cell[k]
                                    for k in (
                                        "recommendation",
                                        "recommendation_pass",
                                        "error",
                                        "grading",
                                    )
                                    if k in cell
                                }
                                save(completed_path, completed)
                        records.append(cell)
    summary = []
    for size in manifest["sizes"]:
        for budget in manifest["source_budgets"]:
            for method, variant in [
                ("direct", "full"),
                ("hints", "full"),
                ("intentrag", "full"),
                ("intentrag", "without_roles"),
                ("intentrag", "global_scope"),
            ]:
                rows = [
                    r
                    for r in records
                    if (r["size"], r["budget"], r["method"], r["variant"])
                    == (size, budget, method, variant)
                    and r["coverage"] is not None
                ]
                summary.append(
                    {
                        "size": size,
                        "budget": budget,
                        "method": method,
                        "variant": variant,
                        "covered": sum(r["coverage"] for r in rows),
                        "total": len(rows),
                    }
                )
    recommendation_summary = []
    for row in summary:
        group = [
            r
            for r in records
            if (r["size"], r["budget"], r["method"], r["variant"])
            == (row["size"], row["budget"], row["method"], row["variant"])
        ]
        scored = [r for r in group if "recommendation_pass" in r]
        recommendation_summary.append(
            {
                **{k: row[k] for k in ("size", "budget", "method", "variant")},
                "passed": sum(r["recommendation_pass"] for r in scored),
                "evaluated": len(scored),
                "planned": len(group),
                "errors": sum("error" in r for r in scored),
            }
        )
    save(
        args.output / "results.json",
        {
            "scope": "Frozen-plan evidence-access audit; recommendation scoring only where responses exist",
            "summary": summary,
            "recommendation_summary": recommendation_summary,
            "records": records,
            "live_blocked": blocked,
        },
    )
    print(
        json.dumps(
            {"retrieval": summary, "recommendations": recommendation_summary}, indent=2
        )
    )
    return 2 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
