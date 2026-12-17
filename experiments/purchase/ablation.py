"""Replay A-E from paired purchase runs and optionally evaluate F."""

import argparse
import hashlib
import json
import os
from math import comb
from pathlib import Path

import evaluate

ROOT = Path("runs/purchase")


def paired(rows, left, right):
    wins = sum(r[left]["hit"] and not r[right]["hit"] for r in rows)
    losses = sum(r[right]["hit"] and not r[left]["hit"] for r in rows)
    n = wins + losses
    tail = sum(comb(n, i) for i in range(min(wins, losses) + 1))
    return {
        "wins": wins,
        "losses": losses,
        "ties": len(rows) - n,
        "delta_pp": round(100 * (wins - losses) / len(rows), 2),
        "exact_p": min(1, 2 * tail / 2**n),
    }


def summarize(rows, arms):
    scores = {}
    for arm in arms:
        hits = sum(row[arm]["hit"] for row in rows)
        scores[arm] = {"hits": hits, "rate": round(hits / len(rows), 5)}
    pairs = ["BA", "CB", "DB", "EC", "ED", "FE"]
    return {
        "n": len(rows),
        "scores": scores,
        "paired": {f"{a}-{b}": paired(rows, a, b) for a, b in pairs if a in arms},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test"])
    parser.add_argument("--live", action="store_true", help="Include F via API")
    parser.add_argument(
        "--segment", choices=["condition", "other"], default="condition"
    )
    args = parser.parse_args()
    raw = (ROOT / "dataset.jsonl").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != json.loads((ROOT / "manifest.json").read_text())["sha256"]:
        parser.error("Dataset checksum mismatch")
    cases = [
        r
        for r in map(json.loads, raw.splitlines())
        if r["split"] == args.split and r["segment"] == args.segment
    ]
    tag = f"{args.split}-{args.segment}"
    source = ROOT / f"live-{tag}.jsonl"
    if not source.exists():
        parser.error(
            f"First run ./experiments/purchase/run.sh live {args.split} {args.segment}"
        )
    saved = [json.loads(line) for line in source.read_text().splitlines()]
    runs = {r["id"]: r for r in saved}
    if not cases or len(saved) != len(runs) or set(runs) != {c["id"] for c in cases}:
        parser.error("Incomplete or duplicate cases")
    models = {r["model"] for r in saved}
    if len(models) != 1:
        parser.error("Mixed baseline models")
    model = models.pop()
    evaluate.load_workspace_env()
    if args.live and os.getenv("LLM_MODEL") != model:
        parser.error("LLM_MODEL differs from the baseline model")
    cache = ROOT / "cache" / hashlib.sha256(model.encode()).hexdigest()[:16]
    cache.mkdir(parents=True, exist_ok=True)
    arms = "ABCDEF" if args.live else "ABCDE"
    rows = []
    for i, case in enumerate(cases, 1):
        run = runs[case["id"]]
        generic = run["generic"]
        intent = run["requirements"]
        original = evaluate.evaluate(case, cache, "offline")["original"]
        selections = {
            "A": original["top5"][:2],
            "B": generic["top5"][:2],
            "C": intent["top5"][:2],
            "D": generic["recommendations"],
            "E": intent["recommendations"],
        }
        for method in (generic, intent):
            if not set(method["recommendations"]) <= set(method["top5"]) or any(
                str(pid) not in case["candidates"] for pid in method["top5"]
            ):
                raise ValueError(f"Invalid saved candidates for {case['id']}")
        if args.live:
            print(f"F {i}/{len(cases)}", flush=True)
            top = intent["top5"]
            titles = [case["candidates"][str(pid)] for pid in top]
            picks = evaluate.recommend(
                case["query"], titles, cache, conditions=intent["queries"]
            )
            selections["F"] = [top[j] for j in picks]
        row = {"id": case["id"], "category": case["category"]}
        for arm, selected in selections.items():
            row[arm] = {
                "selected": selected,
                "hit": bool(set(selected).intersection(case["purchased"])),
            }
        rows.append(row)
    summary = summarize(rows, arms)
    summary.update(
        model=model, dataset_sha256=digest, split=args.split, segment=args.segment
    )
    summary["categories"] = {
        category: summarize([r for r in rows if r["category"] == category], arms)
        for category in sorted({r["category"] for r in rows})
    }
    prefix = ROOT / f"ablation-{tag}-{arms}"
    for suffix, content in [
        (".jsonl", "".join(json.dumps(r) + "\n" for r in rows)),
        (".json", json.dumps(summary, indent=2) + "\n"),
    ]:
        target = prefix.with_suffix(suffix)
        temp = target.with_suffix(suffix + ".tmp")
        temp.write_text(content)
        temp.replace(target)
    print(summary["scores"])
    print(summary["paired"])
    print(prefix.with_suffix(".json"))


if __name__ == "__main__":
    main()
