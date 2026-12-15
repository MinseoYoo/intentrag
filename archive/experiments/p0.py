"""P0 evaluation. Retrieval never receives the reference scopes."""

import json
from collections import Counter
from pathlib import Path
from statistics import median

from archive.experiments.p0_design import GROUPS, KINDS, design
from experiments.binding import allocate
from experiments.compound import Plan, clarify, execute
from experiments.compound_check import prune
from experiments.compound_run import reference, scope
from experiments.evidence_search import BM25, QUERIES
from experiments.sony_mixed import resolve
from experiments.sony_routes import matches, prepare
from intentrag.plan import decode
from pilot.sony.audit import rows


class Search:
    def __init__(self, source):
        self.engine, self.examples, _ = prepare(source)
        self.index = BM25(rows(source))
        self.merged = {}

    def rank(self, aspects):
        if aspects not in self.merged:
            self.merged[aspects] = self.index.rank(
                " ".join(QUERIES[a] for a in sorted(aspects))
            )
        return self.merged[aspects]

    def search(self, ids, plan, mode):
        if mode in ("full", "no_edges"):
            return execute(self.engine, ids, plan, blocked=mode == "no_edges")
        if mode == "global":
            edges = frozenset((r, a) for r in plan.rules for a in plan.aspects)
            return execute(self.engine, ids, Plan(plan.rules, plan.aspects, edges))
        if mode == "naive":
            # One unpartitioned top 20 list, presented as the common pool for every purpose.
            top = [
                (d["model"], d["line"])
                for d in self.rank(plan.aspects)
                if d["model"] in ids
            ][:20]
            return {
                "calls": 1,
                "reviews": {a: top for a in plan.aspects},
                "unique_slots": len(top),
            }
        if mode not in ("sequential", "no_balance", "no_binding", "no_decompose"):
            raise ValueError(mode)
        out = {}
        calls = int(bool(plan.rules))
        allowed = {
            r: {m for m in ids if matches(self.engine.catalog[m], r)}
            for r in plan.rules
        }
        for a in sorted(plan.aspects):
            targets = set(ids)
            for r, b in plan.edges:
                if a == b:
                    targets &= allowed[r]
            out[a] = []
            if not targets:
                continue
            calls += 1
            if mode == "no_binding":
                targets = set(self.engine.catalog)
            quota = 20 // len(plan.aspects)
            ranked = (
                self.rank(plan.aspects)
                if mode == "no_decompose"
                else self.engine.rankings[a]
            )
            if mode == "no_balance":
                top = [d for d in ranked if d["model"] in targets][:quota]
            else:
                top = allocate(ranked, sorted(targets), quota - quota % len(targets))
            out[a] = [(d["model"], d["line"]) for d in top]
        return {"calls": calls, "reviews": out}


def score(search, row, plan, mode="full", validate=True, drop_extra=True):
    query = row["query"]
    ids = resolve(query)
    if plan is None:
        return {"status": "invalid", "ok": False, "scope_ok": False}
    if validate and drop_extra:
        plan = prune(query, plan)
    if not plan.aspects or not ids or (validate and clarify(query, plan)):
        return {"status": "clarify", "ok": False, "scope_ok": False}
    trace = search.search(ids, plan, mode)
    result = scope(trace, row["targets"])
    expected = reference(row["rules"], row["filters"])
    slots = trace.get("unique_slots", result["rows"])
    assert slots <= 20
    hits = sum(
        (a, m, line) in search.examples and m in row["targets"].get(a, [])
        for a, docs in trace["reviews"].items()
        for m, line in docs
    )
    return {
        "status": "executed",
        "ok": result["scope_ok"] and plan == expected,
        "calls": trace["calls"],
        "slots": slots,
        "hits": hits,
        **result,
    }


def summarize(data):
    return {
        "n": len(data),
        "silent_scope_errors": sum(
            d["status"] == "executed" and not d["scope_ok"] for d in data
        ),
        "plan_only_errors": sum(d["scope_ok"] and not d["ok"] for d in data),
        **dict(Counter(d["status"] for d in data)),
        **{
            k: sum(d.get(k, 0) for d in data)
            for k in ("ok", "scope_ok", "calls", "slots", "rows", "off_target", "hits")
        },
        "missing_pairs": sum(len(d.get("missing_pairs", [])) for d in data),
        "complete_pairs": sum(
            a["ok"] and b["ok"] for a, b in zip(data[::2], data[1::2], strict=True)
        ),
    }


def oracle(search, data):
    results = {}
    for m in (
        "full",
        "sequential",
        "no_edges",
        "global",
        "naive",
        "no_balance",
        "no_binding",
        "no_decompose",
    ):
        runs = [
            score(search, row, reference(row["rules"], row["filters"]), m, False)
            for row in data
        ]
        results[m] = summarize(runs)
    results["shared_set_upper_bound"] = sum(
        len({tuple(x) for x in row["targets"].values()}) == 1 for row in data
    )
    return results


def validate_archive(archive):
    expected = design()
    if expected["protocol"] != archive["protocol"]:
        raise ValueError("protocol mismatch")
    models = set()
    for row, original in zip(archive["rows"], expected["rows"], strict=True):
        if {k: v for k, v in row.items() if k != "responses"} != original or set(
            row["responses"]
        ) != set(KINDS):
            raise ValueError("case mismatch")
        for k, d in row["responses"].items():
            if d["prompt_sha256"] != row["prompts"][k]:
                raise ValueError("response mismatch")
            models.add(d["model"])
    if len(models) != 1:
        raise ValueError("mixed models")


def compare(rows, method, other):
    pairs = Counter()
    wins = losses = 0
    for d in rows:
        delta = int(d[method]["ok"]) - int(d[other]["ok"])
        pairs[d["family"]] += delta
        wins += delta > 0
        losses += delta < 0
    return {
        "wins": wins,
        "losses": losses,
        "ties": len(rows) - wins - losses,
        "family_wins": sum(v > 0 for v in pairs.values()),
        "family_losses": sum(v < 0 for v in pairs.values()),
    }


def report(search, archive):
    validate_archive(archive)
    data = archive["rows"]
    results = []
    costs = {}
    for k in KINDS:
        answers = [row["responses"][k] for row in data]
        costs[k] = {
            "at_cap": sum(x["usage"]["output"] == 2048 for x in answers),
            "median_ms": round(median(x["ms"] for x in answers), 3),
            "blank": sum(not x["raw"] for x in answers),
            **{
                token: sum(x["usage"][token] for x in answers)
                if all(x["usage"][token] is not None for x in answers)
                else None
                for token in ("input", "output")
            },
        }
    modes = (
        "global",
        "naive",
        "sequential",
        "no_edges",
        "no_binding",
        "no_balance",
        "no_decompose",
    )
    for row in data:
        expected = reference(row["rules"], row["filters"])
        item = {"family": row["family"], "group": row["group"]}
        for kind in KINDS:
            try:
                plan = decode(row["responses"][kind]["raw"], kind)
            except ValueError:
                plan = None
            item[kind] = score(search, row, plan)
            item[kind + "_raw"] = score(search, row, plan, validate=False)
            item[kind + "_guard"] = score(search, row, plan, drop_extra=False)
            if plan is not None:
                item[kind]["errors"] = {
                    "omission": sorted(
                        (expected.rules | expected.aspects)
                        - (plan.rules | plan.aspects)
                    ),
                    "extra": sorted(
                        (plan.rules | plan.aspects)
                        - (expected.rules | expected.aspects)
                    ),
                    "edges": sorted(plan.edges ^ expected.edges),
                }
            if kind == "graph":
                for m in modes:
                    item[m] = score(search, row, plan, m)
        results.append(item)
    methods = (
        *KINDS,
        *(k + suffix for suffix in ("_raw", "_guard") for k in KINDS),
        *modes,
    )

    def aggregate(batch):
        return {k: summarize([r[k] for r in batch]) for k in methods}

    errors = {}
    for k in KINDS:
        valid = [r[k]["errors"] for r in results if "errors" in r[k]]
        errors[k] = {
            "valid": len(valid),
            **{
                key: sum(bool(r[key]) for r in valid)
                for key in ("omission", "extra", "edges")
            },
            "wrong_edges_only": sum(
                not r["extra"] and not r["omission"] and bool(r["edges"]) for r in valid
            ),
        }
    equal = [r for r in results if all(r[k]["status"] == "executed" for k in KINDS)]
    return {
        "common_executions": {
            k: {
                "n": len(equal),
                "ok": sum(r[k]["ok"] for r in equal),
                "scope_ok": sum(r[k]["scope_ok"] for r in equal),
            }
            for k in KINDS
        },
        "oracle": oracle(search, data),
        "costs": costs,
        "raw_errors": errors,
        "totals": aggregate(results),
        "groups": {
            g: aggregate([v for v in results if v["group"] == g]) for g in GROUPS
        },
        "paired": {k: compare(results, "graph", k) for k in methods if k != "graph"},
        "cases": results,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("records", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    archive = json.loads(args.records.read_text())
    result = report(Search(Path("runs/full/reviews.jsonl")), archive)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(result["totals"])
