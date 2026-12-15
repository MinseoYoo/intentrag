"""Blinded paired comparison. Query features and review tags are inputs, never gold."""

import hashlib
import json
import random
import sys
from pathlib import Path

from pilot.sony.audit import audit, rows
from pilot.sony.extract import MODELS
from .tag import expand


def render(q, reviews, match):
    reviews = list(expand(reviews))
    cards = []
    rejected = []
    for model in q["models"]:
        candidates = [
            r for r in reviews if r["model"] == model and r["send"] and r["reaction"]
        ]

        def fits(r):
            return all(r[k] for k in q["conditions"])

        candidates.sort(key=lambda r: (not (match and fits(r)), r["rid"]))
        if not candidates:
            continue
        first = candidates[0]
        counter = next(
            (
                r
                for r in candidates
                if fits(r) and r["polarity"] in ("negative", "mixed")
            ),
            None,
        )
        evidence = [first] + ([counter] if counter and counter != first else [])
        if counter == first:
            positive = next(
                (r for r in candidates if fits(r) and r["polarity"] == "positive"), None
            )
            if positive:
                evidence.append(positive)
        ok = fits(first) and first["polarity"] == "positive" and not counter
        if counter and all(r["polarity"] == "negative" for r in candidates if fits(r)):
            rejected.append(model)
        cards.append(
            {
                "model": model,
                "eligible": ok,
                "evidence": [(r["rid"], r["text"]) for r in evidence],
            }
        )
    picks = [c for c in cards if c["eligible"]][:2]
    if picks:
        return {"state": "present", "cards": picks}
    if q["models"] and len(rejected) == len(q["models"]):
        return {"state": "absent", "cards": [], "reasons": cards}
    return {
        "state": "unknown",
        "cards": [c for c in cards if c["model"] not in rejected][:2],
        "unconfirmed": q["conditions"],
    }


def hashes(root):
    return {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest()
        for name in (
            "gold.jsonl",
            "queries.jsonl",
            "tags.jsonl",
            "key.json",
            "blind.jsonl",
            "reviews.jsonl",
            "labels.csv",
            "manifest.json",
        )
    }


def load_gold(root, queries):
    answers = rows(root / "gold.jsonl")
    gold = {x["id"]: x for x in answers}
    if len(answers) != len(gold) or set(gold) != {q["id"] for q in queries}:
        raise ValueError("gold IDs")
    for q in queries:
        x = gold[q["id"]]
        if (
            x["state"] not in ("present", "absent", "unknown")
            or bool(x["allowed"]) != (x["state"] == "present")
            or not set(x["allowed"]) <= set(q["models"])
        ):
            raise ValueError("invalid gold")
    return gold


def prepare(root):
    if not audit(root)["ready"]:
        raise ValueError("P0 incomplete")
    queries = rows(root / "queries.jsonl")
    if len({q["family"] for q in queries}) != len(queries) or len(
        {q["id"] for q in queries}
    ) != len(queries):
        raise ValueError("duplicate query family or ID")
    if not queries or not (root / "gold.jsonl").exists():
        raise ValueError("freeze gold before preparing")
    if len({" ".join(q["text"].split()).casefold() for q in queries}) != len(queries):
        raise ValueError("duplicate request")
    load_gold(root, queries)
    reviews = rows(root / "reviews.jsonl")
    records = rows(root / "tags.jsonl")
    tags = {r["rid"]: r for r in records}
    if len(tags) != len(records) or set(tags) != {r["rid"] for r in reviews}:
        raise ValueError("tag IDs")
    for r in reviews:
        t = tags[r["rid"]]
        for k in ("send", "reaction", "wind", "walking"):
            if type(t[k]) is not bool:
                raise ValueError(k)
            r[k] = t[k]
        if t["polarity"] not in ("positive", "negative", "mixed", "unknown"):
            raise ValueError("polarity")
        r["polarity"] = t["polarity"]
        if "spans" in t:
            for span in t["spans"]:
                if (
                    not span["text"]
                    or span["text"] not in r["text"]
                    or span["polarity"] not in ("positive", "negative", "mixed")
                    or any(type(span[k]) is not bool for k in ("wind", "walking"))
                ):
                    raise ValueError("invalid span")
            r["spans"] = t["spans"]
    pairs = []
    for q in queries:
        if (
            not q["models"]
            or not set(q["models"]) <= set(MODELS)
            or not set(q["conditions"]) <= {"wind", "walking"}
            or len(set(q["models"])) != len(q["models"])
        ):
            raise ValueError(q)
        for method in ("base", "env"):
            pairs.append(
                (
                    q["id"],
                    method,
                    {
                        "query": q["text"],
                        "response": render(q, reviews, method == "env"),
                    },
                )
            )
    random.SystemRandom().shuffle(pairs)
    with (
        (root / "key.json").open("x") as key,
        (root / "blind.jsonl").open("x") as blind,
    ):
        json.dump([[qid, m] for qid, m, _ in pairs], key)
        for i, (_, _, record) in enumerate(pairs):
            print(json.dumps(dict(index=i, **record), ensure_ascii=False), file=blind)

    (root / "freeze.json").write_text(json.dumps(hashes(root)))


def score(root):
    if hashes(root) != json.loads((root / "freeze.json").read_text()):
        raise ValueError("frozen inputs changed")
    responses = rows(root / "blind.jsonl")
    answers = load_gold(root, rows(root / "queries.jsonl"))
    accepted = {qid: set(x["allowed"]) for qid, x in answers.items()}
    gold = {qid: x["state"] for qid, x in answers.items()}
    key = json.loads((root / "key.json").read_text())
    decisions = (
        rows(root / "consensus.jsonl") if (root / "consensus.jsonl").exists() else []
    )
    reconciled = {x["index"]: x for x in decisions}
    if len(reconciled) != len(decisions) or any(
        not x.get("reason", "").strip() for x in decisions
    ):
        raise ValueError("consensus must include one reason per resolved record")
    fields = ("screen", "evidence", "hit", "violation")
    grades = {}
    for name in ("grader1", "grader2"):
        records = rows(root / (name + ".jsonl"))
        grades[name] = {x["index"]: x for x in records}
        if len(records) != len(key) or set(grades[name]) != set(range(len(key))):
            raise ValueError(name)
    results = {}
    disagreements = []
    unresolved = []
    for i, (qid, m) in enumerate(key):
        a, b = [g[i] for g in grades.values()]
        for field in fields:
            if any(type(x[field]) is not bool for x in (a, b)):
                raise ValueError(field)
        if any(a[k] != b[k] for k in fields):
            disagreements.append(i)
            if i in reconciled:
                decision = reconciled[i]
                if any(
                    type(decision[k]) is not bool or decision[k] not in (a[k], b[k])
                    for k in fields
                ):
                    raise ValueError("invalid consensus")
                a = b = decision
            else:
                unresolved.append(i)
        violation = a["violation"] or b["violation"]
        response = responses[i]["response"]
        picks = {c["model"] for c in response["cards"] if c["eligible"]}
        hit = bool(accepted[qid] & picks) and a["hit"] and b["hit"]
        ok = (
            response["state"] == gold[qid]
            and not violation
            and i not in unresolved
            and a["screen"]
            and a["evidence"]
            and (gold[qid] != "present" or hit)
        )
        results.setdefault(qid, {})[m] = (int(ok), int(hit), int(violation))
    if set(reconciled) - set(disagreements):
        raise ValueError("consensus on undisputed index")
    if set(gold) != set(results):
        raise ValueError("gold mismatch")

    def totals(m):
        return [sum(v[m][j] for v in results.values()) for j in range(3)]

    base, env = totals("base"), totals("env")
    changes = [v["env"][0] - v["base"][0] for v in results.values()]
    states = {s: list(gold.values()).count(s) for s in ("present", "absent", "unknown")}
    return {
        "n": len(results),
        "states": states,
        "by_state": {
            s: {
                m: sum(v[m][0] for q, v in results.items() if gold[q] == s)
                for m in ("base", "env")
            }
            for s in states
        },
        "base": base,
        "env": env,
        "disagreements": disagreements,
        "unresolved": unresolved,
        "initial_agreement": len(key) - len(disagreements),
        "balanced": min(states.values()) == 4 and len(results) == 12,
        "improved": changes.count(1),
        "lost": changes.count(-1),
        "tied": changes.count(0),
        "advance": len(results) == 12
        and env[0] - base[0] >= 2
        and env[1] >= base[1]
        and not env[2]
        and not unresolved,
    }


if __name__ == "__main__":
    root = Path(sys.argv[2])
    result = {"prepare": prepare, "score": score}[sys.argv[1]](root)
    if result is not None:
        print(json.dumps(result, indent=2))
