"""Same frozen requests and imported graders; architecture is the treatment."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter, sleep

from intentrag.discovery import Discovery
from intentrag.revised import RevisedDiscovery

from .discovery_comparison import grade, save
from .discovery_followup import score
from .discovery_pilot import CASES, ROOT
from .evaluation_cases import load_cases, summarize
from .llm import ApiModel, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite", choices=["initial16", "followup12"], default="initial16"
    )
    parser.add_argument("--output", type=Path, default=ROOT / "runs/revised-initial16")
    parser.add_argument(
        "--fresh-baseline",
        action="store_true",
        help="Run legacy architecture afresh as well as the new architecture",
    )
    parser.add_argument(
        "--cases",
        type=Path,
        help="External JSON array or JSONL requests with gold labels",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate requests and sources without model calls",
    )
    args = parser.parse_args()
    if args.cases:
        args.fresh_baseline = True
    args.output.mkdir(parents=True, exist_ok=True)
    source = (
        CASES
        if args.suite == "initial16"
        else ROOT / "experiments/discovery-followup-cases.json"
    )
    source = args.cases.resolve() if args.cases else source
    cases = load_cases(source) if args.cases else json.loads(source.read_text())
    if args.cases:
        seed = ROOT / "data/prototype-v1"
        products = {
            json.loads(line)["product_id"]
            for line in (seed / "products.jsonl").read_text().splitlines()
        }
        sources = {
            json.loads(line)["source_id"]: json.loads(line)["product_id"]
            for line in (seed / "official_facts.jsonl").read_text().splitlines()
        }
        # Review IDs may also be used as gold evidence.
        products_data = [
            json.loads(line)
            for line in (seed / "products.jsonl").read_text().splitlines()
        ]
        aliases = {
            name: p["product_id"]
            for p in products_data
            for name in (p["model"], p.get("model_code"))
            if name
        }
        sources.update(
            {
                row["rid"]: aliases[row["model"]]
                for row in (
                    json.loads(line)
                    for line in (ROOT / "runs/full/reviews.jsonl")
                    .read_text()
                    .splitlines()
                )
            }
        )
        for case in cases:
            gold = case["gold"]
            if (set(gold["allowed"]) | set(gold["forbidden"])) - products:
                raise ValueError(f"Unknown product in {case['id']}")
            for pid, ids in gold["sources"].items():
                for source_id in ids:
                    if source_id not in sources or sources[source_id] != pid:
                        raise ValueError(
                            f"Unknown or wrong-product source in {case['id']}: {source_id}"
                        )
        if args.validate_only:
            print(
                json.dumps(
                    {
                        "validated": len(cases),
                        "families": len({c["family"] for c in cases}),
                    }
                )
            )
            return 0
    elif args.validate_only:
        print(json.dumps({"validated": len(cases)}))
        return 0
    baseline_dir = ROOT / (
        "runs/discovery-main-v3-corrected"
        if args.suite == "initial16"
        else "runs/discovery-followup-v3-comparison-audit"
    )
    _, name, _ = settings()
    inputs = [
        source,
        Path(__file__),
        ROOT / "experiments/evaluation_cases.py",
        ROOT / "intentrag/discovery.py",
        ROOT / "experiments/discovery_comparison.py",
        ROOT / "experiments/discovery_followup.py",
    ]
    inputs += sorted((ROOT / "intentrag/revised").glob("*.py"))
    inputs += sorted((ROOT / "data/prototype-v1").glob("*.jsonl"))
    inputs.append(ROOT / "runs/full/reviews.jsonl")
    manifest = {
        "model": name,
        "suite": "external" if args.cases else args.suite,
        "fresh_baseline": args.fresh_baseline,
        "inputs": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
    }
    path = args.output / "manifest.json"
    if path.exists() and json.loads(path.read_text()) != manifest:
        raise ValueError("Inputs changed; use a fresh output directory")
    save(path, manifest)
    model = ApiModel(max_completion_tokens=4096)
    calls = args.output / "calls"
    calls.mkdir(exist_ok=True)

    def complete(prompt):
        path = calls / (hashlib.sha256((name + prompt).encode()).hexdigest() + ".json")
        if path.exists():
            return json.loads(path.read_text())["response"]
        start = perf_counter()
        for attempt in range(3):
            try:
                raw = model.complete(prompt, verbatim=True).text
                break
            except TimeoutError:
                if attempt == 2:
                    raise
                sleep(2**attempt)
            except RuntimeError as error:
                if str(error) not in {
                    "LLM API HTTP 408",
                    "LLM API HTTP 429",
                    "LLM API HTTP 500",
                    "LLM API HTTP 502",
                    "LLM API HTTP 503",
                    "LLM API HTTP 504",
                }:
                    if str(error).startswith("LLM API HTTP"):
                        raise OSError(str(error)) from error
                    raise
                if attempt == 2:
                    raise OSError(str(error)) from error
                sleep(2**attempt)
        save(
            path,
            {
                "prompt": prompt,
                "response": raw,
                "usage": model._usage,
                "seconds": perf_counter() - start,
            },
        )
        return raw

    revised = RevisedDiscovery(ROOT, complete)
    old = Discovery(ROOT, complete)
    records = []
    for index, item in enumerate(cases):
        if not args.cases and args.suite == "initial16":
            case_id, family, query = item

            def evaluate(state, family=family):
                return grade(state, family)["passed"]
        else:
            case_id, query = item["id"], item["message"]

            def evaluate(state, expected=item["gold"]):
                return score(state, expected)

        path = args.output / (case_id + ".json")
        row = (
            json.loads(path.read_text())
            if path.exists()
            else {"id": case_id, "query": query}
        )
        if args.cases:
            row.update(
                group=item["group"],
                family=item["family"],
                provenance=item["provenance"],
                expected_status=item["gold"]["status"],
            )
        archived = (
            json.loads((baseline_dir / (case_id + ".json")).read_text())
            if not args.cases
            else None
        )
        if not args.cases and "baseline" not in row:
            legacy = (
                archived["intentrag"]
                if args.suite == "initial16"
                else archived["systems"]["intentrag"]
            )
            passed = (
                legacy.get("score", {}).get("passed")
                if args.suite == "initial16"
                else legacy["passed"]
            )
            row["baseline"] = {
                "passed": bool(passed),
                "provenance": "archived",
                "error": legacy.get("error"),
            }
        arms = [("revised", revised)]
        if args.fresh_baseline:
            arms.insert(0, ("baseline_fresh", old))
            if index % 2:
                arms.reverse()
        for arm, engine in arms:
            if arm in row:
                continue
            state = {"query": query, "method": "intentrag"}
            try:
                for step in (engine.interpret, engine.retrieve, engine.recommend):
                    state.update(step(state))
                row[arm] = {"state": state, "passed": evaluate(state)}
            except OSError as error:
                save(path, row)
                progress = records + [row]
                names = (
                    (["baseline"] if not args.cases else [])
                    + ["revised"]
                    + (["baseline_fresh"] if args.fresh_baseline else [])
                )
                save(
                    args.output / "results.json", summarize(progress, names, len(cases))
                )
                save(
                    args.output / "connection.json",
                    {"id": case_id, "error": str(error), "arm": arm},
                )
                print(f"Blocked at {case_id} {arm}: {type(error).__name__}", flush=True)
                return 2
            except (ValueError, RuntimeError) as error:
                row[arm] = {"state": state, "passed": False, "error": str(error)}
            save(path, row)
            print(case_id, arm, row[arm]["passed"], flush=True)
        records.append(row)
        arm_names = (
            (["baseline"] if not args.cases else [])
            + ["revised"]
            + (["baseline_fresh"] if args.fresh_baseline else [])
        )
        report = summarize(records, arm_names, len(cases))
        summary = report["summary"]
        save(args.output / "results.json", report)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
