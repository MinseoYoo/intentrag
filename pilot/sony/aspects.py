"""Local, exploratory English heuristics. Review-level signals are not human labels."""

import argparse
import csv
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path

from .audit import rows
from .extract import MODELS

SEED = 42
CUES = {
    "comfort": r"comfort|hurt|pain|sore|fatigue|wear them",
    "retention": r"work(?:ing)? ?out|gym|jog|running|exercis\w*|training|lifting|cycling|fall out|stay in",
    "battery": r"batter|charg|\d+h\b|\b(?:hrs?|hours?)\b",
    "connection": r"bluetooth|connect|pairing|cut(?:s|ting)? out|dropout|signal",
    "anc": r"\banc\b|noise[- ]?(?:cancel|reduction|isolation|suppression)|block[s]? out",
    "calls": r"\bcalls?\b|microphone|\bmic\b|hear me|heard me|my voice|other end|caller",
}
CONTEXT = {
    "comfort": r"\b(?:hours|hrs|all day|prolonged listening|long (?:time|periods?|sessions?)|extended (?:periods?|use)|[2-9]\s*(?:hours?|hrs?))\b",
    "retention": r"\b(?:work(?:ing)? ?out|workouts?|gym|jog(?:ging)?|running|exercis\w*|training|lifting|cycling)\b",
    "battery": r"\b(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten)\s*(?:hours?|hrs?|h)\b",
    "connection": r"bluetooth|connection|connectivity|disconnect|reconnect|signal",
    "anc": r"\banc\b|noise[- ]?cancel\w*",
    "calls": r"hear me|heard me|my voice|my sentences",
}
GOOD = r"(?:great|excellent|amazing|awesome|fantastic|good|incredible|impressive|outstanding|perfect|solid|stable|reliable|flawless|works well|works great|effective)\b"
BAD = r"(?:bad|poor|awful|terrible|horrible|unreliable|weak|unstable|disappointing|useless|ineffective|mediocre|not (?:very |that |so )?(?:good|great|effective)|doesn't work)\b"


def near(subject, quality):
    return rf"(?:{subject})\s*(?:feature |function )?(?:(?:is|was|has been|works|seems) )?(?:(?:really|very|pretty|absolutely|so|quite) )?{quality}|{quality}\s+(?:{subject})"


POS = {
    "comfort": r"\bcomfortable\b|comfortably|without (?:any )?(?:pain|discomfort|hurting)|(?:don't|never|doesn't) hurt|no (?:form of )?discomfort",
    "retention": r"stay(?:s|ed)? (?:put|in)|(?:never|don'?t|didn't|won't|doesn't|not) (?:(?:once|to) )?(?:fall|fell|fallen|slip|come|pop) out|secure(?:ly)?\b",
    "battery": r"\b(?:great|good|excellent|amazing|impressive|fantastic|long) battery life|battery life (?:is )?(?:great|good|excellent|amazing)|lasts? (?:me )?all day",
    "connection": near(
        r"\b(?:bluetooth connection|connection|connectivity|signal)\b", GOOD
    )
    + r"|(?:no|never had any|haven't had any) (?:issues|problems) (?:with |staying )?(?:the )?(?:bluetooth|connect)|never disconnects?|no (?:bluetooth |connection |connectivity )?(?:drops|disconnects|connection issues|connectivity issues)",
    "anc": near(CONTEXT["anc"], GOOD),
    "calls": r"(?:can|could|able to) hear me (?:clearly|fine|well|perfectly|great)|heard me clearly|people can hear me\b|my voice (?:is|was) clear",
}
NEG = {
    "comfort": r"uncomfortable|\bhurt(?:s|ing)?\b|painful|\bsore\b|\bdiscomfort\b",
    "retention": r"(?:fall(?:s|ing)?|fell|slip(?:s|ping)?|pop(?:s|ping)?|come[s]?) out|(?:won't|don't|wouldn't|didn't) stay",
    "battery": r"\bonly\b.{0,22}\b(?:hours?|hrs?)\b|(?:horrible|bad|poor|terrible|awful) battery|(?:dies?|dead|died) (?:in|after|within)",
    "connection": near(
        r"\b(?:bluetooth connection|connection|connectivity|signal)\b", BAD
    )
    + r"|\bdisconnect(?:s|ed|ing)?\b|(?:drops?|loses?|lost|dropping|losing) (?:the )?(?:bluetooth )?(?:connection|signal)|(?:connection|bluetooth) (?:keeps )?(?:drops?|cuts? out|dropping)",
    "anc": near(CONTEXT["anc"], BAD),
    "calls": r"(?:no one|nobody) (?:can|could) hear me|(?:couldn't|can't|cannot|could not|can not|barely|hardly|unable to) hear me|other person would hear gaps|my voice (?:is|was|sounds?) (?:muffled|distant|quiet)",
}
EXCLUDE = {
    "anc": r"purported|cancel\w* seal|passive",
    "battery": r"case|total|recharg|charging time|advertised|supposed to|rated|claims?|takes? .*charg",
    "comfort": r"\b(?:battery|charge|flight time)\b|reading reviews|high end sony|cx plus|have not continuously|whether it is|even fewer",
    "retention": r"running (?:out|water|low)|work out of the box|haven't tried|need to .{0,15}test|may not|probably|not yet",
    "connection": r"disconnect (?:my call|them|it|the)|to disconnect|manually disconnect|i disconnect|tried disconnecting|disconnecting them|scared me|over stable connection|setting|charging (?:box|case)|doesn't have|not manage a stable|never drop|won't keep|don't disconnect|call[s]? (?:gets?|also would) disconnect|connect/disconnect",
}
OTHER = r"airpods?|bose|jabra|samsung|galaxy buds|beats\b|sennheiser|compared (?:with|to)|better than|worse than|\bxm[35]\b|wf-?1000xm[35]"
COMPILED = {
    a: tuple(re.compile(table[a]) for table in (CUES, CONTEXT, POS, NEG)) for a in CUES
}


def classify(text, aspect, model):
    cue, context, pos, neg = COMPILED[aspect]
    text = text.lower().replace("’", "'")
    if not cue.search(text):
        return "none", []
    spans = []
    for s in re.split(r"(?<=[.!?])\s+|<br\s*/?>|[;\n]", text):
        if not context.search(s) or len(s) > 420:
            continue
        if re.search(OTHER, s) or any(
            k != model and re.search(pattern, s)
            for k, pattern in [
                ("WF-LS900N", r"linkbuds|ls900n"),
                ("WF-1000XM4", r"xm ?4"),
                ("WF-C500", r"c ?500"),
            ]
        ):
            continue
        if aspect in EXCLUDE and re.search(EXCLUDE[aspect], s):
            continue
        if aspect == "battery" and not re.search(
            r"battery|last(?:s|ed|ing)?\b|single charge|(?:each|one|per|full) charge|dies?|died|dead|playtime",
            s,
        ):
            continue
        if re.search(r"\b(?:wish|hope|supposed to|would expect)\b", s):
            continue
        positive = bool(pos.search(s))
        negative = bool(neg.search(s))
        if (
            aspect in ("anc", "connection", "comfort", "retention")
            and positive
            and re.search(
                r"\b(?:not|isn't|aren't|wasn't|never) (?:very |that |so )?(?:comfortable|secure|good|great|effective|stable|reliable)",
                s,
            )
        ):
            positive, negative = False, True
        elif aspect in ("comfort", "retention", "connection") and positive:
            negative = bool(neg.search(pos.sub("", s)))
        if aspect == "calls" and negative:
            positive = bool(pos.search(neg.sub("", s)))
        if not (positive or negative or aspect == "battery"):
            continue
        spans.append(
            (
                "mixed"
                if positive and negative
                else "positive"
                if positive
                else "negative"
                if negative
                else "duration",
                s.strip(),
            )
        )
    signs = {p for p, _ in spans} - {"duration"}
    return (
        "mixed"
        if len(signs) > 1
        else next(iter(signs))
        if signs
        else "duration"
        if spans
        else "candidate"
    ), spans


def analyze(data):
    indexed = {}
    for r in data:
        if r["model"] not in MODELS:
            raise ValueError("unknown model")
        if r["rid"] in indexed and indexed[r["rid"]] != r:
            raise ValueError("conflicting review ID")
        indexed[r["rid"]] = r
    queue = []
    report = {}
    for aspect in CUES:
        report[aspect] = {}
        for model in MODELS:
            group = [r for _, r in sorted(indexed.items()) if r["model"] == model]
            strata = {"none": [], "candidate": [], "matched": []}
            counts = Counter()
            authors = set()
            for r in group:
                decision, spans = classify(r["text"], aspect, model)
                bucket = decision if decision in ("none", "candidate") else "matched"
                if bucket == "matched":
                    counts[decision] += 1
                    if r["author"]:
                        authors.add(r["author"])
                strata[bucket].append(
                    {
                        "aspect": aspect,
                        "model": model,
                        "rid": r["rid"],
                        "line": r["line"],
                        "decision": decision,
                        "spans": spans,
                    }
                )
            hits = strata["matched"]
            samples = {}
            for k, v in strata.items():
                selected = (
                    v
                    if k == "matched"
                    else random.Random(f"{SEED}/{aspect}/{model}/{k}").sample(
                        v, min(5, len(v))
                    )
                )
                samples[k] = [x["line"] for x in selected]
                queue.extend(selected)
            report[aspect][model] = {
                "total": len(group),
                "candidates": len(group) - len(strata["none"]),
                "matched": len(hits),
                "authors": len(authors),
                "polarity": dict(counts),
                "opposing_reviews": bool(counts["positive"] and counts["negative"]),
                "lines": samples,
            }
    return report, queue


def verify_examples(data, queue):
    """Check the fixed development cases independently of aggregate counts."""
    chosen = {(x["aspect"], x["line"]): x for x in queue}
    authors = {x["line"]: x["author"] for x in data}
    keys = set()
    writers = set()
    with Path(__file__).with_name("aspect_examples.csv").open() as f:
        for case in csv.DictReader(f):
            line = int(case["line"])
            key = (case["aspect"], case["model"], case["decision"])
            evidence = chosen.get((case["aspect"], line))
            if not evidence or (evidence["model"], evidence["decision"]) != key[1:]:
                raise ValueError(f"example mismatch {line}")
            if key in keys or not authors[line] or authors[line] in writers:
                raise ValueError(f"non-independent example {line}")
            writers.add(authors[line])
            keys.add(key)
    expected = {
        (a, m, d)
        for a in ("comfort", "retention", "connection")
        for m in MODELS
        for d in ("positive", "negative")
    }
    if keys != expected:
        raise ValueError("incomplete development examples")
    return len(keys)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--check-examples", action="store_true")
    args = parser.parse_args()
    data = rows(args.source)
    report, queue = analyze(data)
    if args.check_examples:
        print("checked development examples", verify_examples(data, queue))
    args.out.mkdir(parents=True, exist_ok=False)
    result = {
        "scope": "English heuristic development signals; not human labels",
        "seed": SEED,
        "input_sha256": hashlib.sha256(args.source.read_bytes()).hexdigest(),
        "aspects": report,
    }
    (args.out / "aspects.json").write_text(json.dumps(result, indent=2))
    (args.out / "queue.jsonl").write_text("".join(json.dumps(r) + "\n" for r in queue))
    for name, groups in report.items():
        print(
            name,
            [
                (m, v["candidates"], v["matched"], v["authors"], v["polarity"])
                for m, v in groups.items()
            ],
        )
