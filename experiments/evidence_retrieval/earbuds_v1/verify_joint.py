"""Repeat blind judging, resolve disagreements and compare paired retrieval outcomes."""

import argparse
import json
import os
from math import comb
from pathlib import Path

from judge import PROMPT, judge, load_workspace_env
from pool import indexed, score, sha, validated


def save(path, text):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def review(path, items, model, endpoint, api_key, snapshot):
    cache = path.parent / (path.stem + "-cache")
    cache.mkdir(exist_ok=True)
    settings = cache / "settings.json"
    config = dict(model=model, endpoint=endpoint, snapshot=snapshot, prompt=PROMPT)
    if settings.exists() and json.loads(settings.read_text()) != config:
        raise SystemExit(f"Model, pool or prompt changed in {cache}")
    save(settings, json.dumps(config))
    rows = []
    for number, item in enumerate(items, 1):
        file = cache / (item["item_id"] + ".json")
        if file.exists():
            row = json.loads(file.read_text())
        else:
            print(f"{path.name} {number}/{len(items)}", flush=True)
            row = judge(item, model, endpoint, api_key)
            save(file, json.dumps(row, ensure_ascii=False))
        if row["item_id"] != item["item_id"]:
            raise ValueError(f"Wrong cached item in {file}")
        validated(row, item)
        rows.append(json.dumps(row, ensure_ascii=False) + "\n")
    save(path, "".join(rows))


def compare(result):
    hits = result["sufficient_qids"]
    n = result["requests"]
    target = set(hits["requirements"])
    comparisons = {}
    for name in ("whole", "multi"):
        baseline = set(hits[name])
        wins = len(target - baseline)
        losses = len(baseline - target)
        discordant = wins + losses
        tail = sum(comb(discordant, k) for k in range(min(wins, losses) + 1))
        comparisons[name] = {
            "wins": wins, "losses": losses, "ties": n - discordant,
            "difference_pp": round(100 * (wins - losses) / n, 2),
            "exploratory_exact_mcnemar_p": min(1, 2 * tail / 2**discordant),
        }
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pool", type=Path)
    parser.add_argument("--live", action="store_true", help="Call API for missing judgments")
    parser.add_argument("--model")
    parser.add_argument("--adjudicator")
    args = parser.parse_args()
    root = args.pool
    first = root / "judge-a.jsonl"
    second = root / "judge-b.jsonl"
    final = root / "adjudicated.jsonl"
    manifest = json.loads((root / "manifest.json").read_text())
    for name in ("blind.jsonl", "key.jsonl"):
        if sha(root / name) != manifest[name]:
            raise ValueError("Pool snapshot changed")
    items = indexed(root / "blind.jsonl", "item_id")
    rows = indexed(first, "item_id")
    if rows.keys() != items.keys():
        raise ValueError("Incomplete judge A")
    for key, item in items.items():
        validated(rows[key], item)
    print(f"Validated {len(items)} pairs from judge A")
    model = args.model or os.getenv("OPENAI_MODEL") or os.getenv("LLM_MODEL")
    token = os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
    load_workspace_env()
    model = model or os.getenv("OPENAI_MODEL") or os.getenv("LLM_MODEL")
    token = token or os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
    endpoint = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/") + "/chat/completions"

    def complete(path, subset, selected):
        if path.exists():
            return
        if not args.live:
            print(f"Pending {path.name}: {len(subset)} pairs. Use --live to continue.")
            raise SystemExit(0)
        if not token or not selected:
            parser.error("Missing API key or model")
        review(path, subset, selected, endpoint, token, manifest["blind.jsonl"])

    complete(second, list(items.values()), model)
    result = score(root, first, second)
    pending = result.get("needs_adjudication", [])
    print(f"Disagreements: {len(pending)} pairs")
    if pending:
        complete(final, [items[i] for i in pending], args.adjudicator or model)
        result = score(root, first, second, final)
        if "needs_adjudication" in result:
            raise ValueError("Incomplete adjudication")
    result["adjudicated_pairs"] = len(pending)
    result["requirements_vs"] = compare(result)
    report = json.dumps(result, indent=2)
    save(root / "verification.json", report + "\n")
    print(report)


if __name__ == "__main__":
    main()
