"""Paired retrieval-only benchmark. Only read reference judgments after retrieval."""

import argparse
import hashlib
import json
import os
import re
from itertools import zip_longest
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen

from build import DATA, LABEL, read, sha, write

from intentrag.search import BM25, tokens

ARMS = ("whole", "multi", "requirements")
PROMPT = """Convert this Korean shopping request to English BM25 keyword queries. Return JSON only:
{"whole":["one faithful full request translation as keywords including specs"],
"multi":["whole request keyword rewrite","different whole request synonym rewrite"],
"requirements":["specific buyer experience evidence to find","second experience evidence or paraphrase of the first"]}.
For multi do not split the request. For requirements exclude listing constraints; retain context, polarity and direction. Never invent conditions. No commentary."""
# General lexical smoke test, built with knowledge of the benchmark vocabulary.
WORDS = r"""작은|작아 small little
귀 ear ears
편하|편안|편했 comfortable comfort
고정|맞고 fit secure
빠 fall loose
달리|러닝|달릴 running run
헬스|체육관 gym workout
땀 sweat sweating
자전거|사이클 cycling bike
샤워 shower showering
비에|가랑비 rain rainy
안경 glasses eyeglasses
헬멧 helmet helmets
시간 hours long
옆으로 side sleeping
팁 tips sizes
한쪽|한\s?귀 one single
주머니 pocket pocketable
자석|자력 magnet magnetic
뚜껑|덮개 lid cover
충전 charge charging
배터리|잔량 battery power
표시 indicator display
무선\s?충전|선\s?없이 wireless charger
케이스|충전함 case box
케이블|usb|c타입 usb cable
빠르|금방|빠른 quickly fast
온종일|하루 day lasts
일주일 week days
연결|재접속 connect connection
페어링 pairing pair
거리|범위 range distance
지연|늦|밀린|딜레이 lag delay
게임 gaming games
줌|zoom zoom meetings
전화|통화 call calls
상대|목소리 hear voice
마이크 microphone mic
바람 wind windy
기내|비행 airplane flight
잔디 mowing lawn
소음|캔슬 noise cancellation
주변|외부 ambient transparency
터치 touch controls
음량|볼륨 volume control
버튼 buttons button
민감|예민 sensitive touch
앱 app application
eq|이퀄라이저 equalizer eq
베이스|저음 bass low
보컬|노랫소리 vocals clear
팟캐스트 podcast podcasts
오디오북 audiobooks audiobook
클래식 classical music
영화 movies movie
스테레오 stereo sound
이어폰|이어버드 earbuds buds
블루투스|bluetooth bluetooth wireless"""
LEX = [
    (re.compile(a, re.IGNORECASE), b, c)
    for a, b, c in (line.split() for line in WORDS.splitlines())
]


def offline(q):
    def words(text, i):
        return " ".join(
            dict.fromkeys(pair[i] for pattern, *pair in LEX if pattern.search(text))
        )

    general = words(q, 0) or "earbuds"
    parts = re.split(
        r"후기와|평과|경험과|사례도 있고|평가한 후기와|지만|사람과|경험도 있고|평이 있지만",
        q,
        maxsplit=1,
    )
    specific = [re.sub("earbuds|bluetooth", "", words(p, 0)).strip() for p in parts]
    if len(specific) == 1:
        specific.append(re.sub("buds|wireless", "", words(q, 1)).strip())
    specs = " ".join(re.findall(r"IP[X56]\d|5\.\d", q))
    return {
        "whole": [(general + " " + specs).strip()],
        "multi": [general, words(q, 1) or general],
        "requirements": [s or general for s in specific],
    }


def normalize_queries(queries):
    if not isinstance(queries, dict):
        raise TypeError("Query response must be an object")
    normalized = {}
    for arm, n in zip(ARMS, [1, 2, 2], strict=True):
        values = queries.get(arm)
        if isinstance(values, str):
            values = [values]
        if arm == "whole" and isinstance(values, list) and values:
            values = values[:1]
        if (
            not isinstance(values, list)
            or len(values) != n
            or not all(isinstance(v, str) and tokens(v) for v in values)
        ):
            raise ValueError(f"Invalid queries for {arm}: expected {n} English strings")
        normalized[arm] = values
    return normalized


def plan(q, model, cache, attempt=0):
    if not model:
        return offline(q), {}, False
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": q},
            ],
            "response_format": {"type": "json_object"},
            "max_completion_tokens": 4000,
        }
    ).encode()
    path = cache / (hashlib.sha256(body).hexdigest() + ".json")
    if not path.exists():
        for diagnostic in sorted(cache.glob(path.stem + ".invalid-*.json")):
            try:
                saved = json.loads(diagnostic.read_text())
                normalize_queries(json.loads(saved["choices"][0]["message"]["content"]))
            except (ValueError, KeyError, TypeError):
                continue
            path.write_text(json.dumps(saved))
            break
    cached = path.exists()
    if cached:
        result = json.loads(path.read_text())
    else:
        req = Request(
            os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
            + "/chat/completions",
            data=body,
            headers={
                "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                "Content-Type": "application/json",
            },
        )
        with urlopen(req, timeout=120) as response:
            result = json.load(response)
    try:
        queries = normalize_queries(
            json.loads(result["choices"][0]["message"]["content"])
        )
    except (ValueError, KeyError, TypeError) as error:
        cache.mkdir(parents=True, exist_ok=True)
        diagnostic = path.with_name(path.stem + f".invalid-{attempt}.json")
        diagnostic.write_text(json.dumps(result))
        if cached:
            path.unlink()
        if attempt >= 2:
            raise ValueError(f"{error}; response saved to {diagnostic}") from error
        queries, usage, called = plan(q, model, cache, attempt + 1)
        for key, value in result.get("usage", {}).items():
            if isinstance(value, (int, float)):
                usage[key] = usage.get(key, 0) + value
        return queries, usage, called
    if not cached:
        cache.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result))
    return queries, result.get("usage", {}), not cached


def merge(ranks, budget):
    selected = {}
    for group in zip_longest(*ranks):
        for row in group:
            if row is not None:
                selected[row["rid"]] = row["product_id"]
            if len(selected) == budget:
                return selected
    return selected


def retrieve(row, index, products, args):
    q = row["query"]
    ip = re.search(r"IP[X56]\d", q)
    bt = re.search(r"\b[45]\.\d", q)
    candidates = {
        p["product_id"]: p["source_id"]
        for p in products
        if (not ip or p["ip"] == ip[0]) and (not bt or p["bluetooth"] == bt[0])
    }
    # Keep full-corpus IDF and length normalization, restrict scored rows only.
    queries, usage, called = (
        plan(q, args.model, args.out.parent / "plan-cache")
        if candidates
        else ({}, {}, False)
    )
    result = {
        "qid": row["qid"],
        "candidates": list(candidates),
        "usage": usage,
        "api_call": called,
    }
    for arm in ARMS:
        start = perf_counter()
        searches = queries.get(arm, [])
        hits = merge(
            [index.rank(s, candidates=candidates) for s in searches], args.budget
        )
        result[arm] = {
            "queries": searches,
            "source_ids": [*candidates.values(), *hits],
            "reviews": hits,
            "search_ms": round(1000 * (perf_counter() - start), 2),
        }
    return result


def evaluate(split, rows, out):
    labels = {x["qid"]: x for x in read(LABEL / split / "labels.jsonl")}
    eligible = []
    for r in rows:
        label = labels.pop(r["qid"])
        r["reference_status"] = label["status"]
        if label["status"] == "eligible":
            r["hit"] = {
                a: any(
                    set(g) <= set(r[a]["source_ids"]) for g in label["sufficient_sets"]
                )
                for a in ARMS
            }
            eligible.append(r["hit"])
    if labels:
        raise ValueError("Missing rows")
    write(out / (split + ".jsonl"), rows)
    pairs = {}
    for a, b in [
        ("multi", "whole"),
        ("requirements", "whole"),
        ("requirements", "multi"),
    ]:
        delta = [int(h[a]) - int(h[b]) for h in eligible]
        pairs[a + " vs " + b] = [delta.count(i) for i in (1, -1, 0)]
    return {
        "total": len(rows),
        "eligible": len(eligible),
        "recovered": {a: sum(h[a] for h in eligible) for a in ARMS},
        "wins_losses_ties": pairs,
        "searches": {a: sum(len(r[a]["queries"]) for r in rows) for a in ARMS},
        "reviews": {a: sum(len(r[a]["reviews"]) for r in rows) for a in ARMS},
        "new_api_calls": sum(r["api_call"] for r in rows),
        "plan_tokens_including_cache": sum(
            r["usage"].get("total_tokens", 0) for r in rows
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--split", choices=["dev", "test", "joint", "all"], default="all"
    )
    parser.add_argument("--budget", type=int, default=12)
    parser.add_argument("--model", help="Opt in to paid OpenAI queries")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.budget < 1:
        parser.error("budget must be positive")
    if args.model and not os.getenv("OPENAI_API_KEY"):
        parser.error("Set OPENAI_API_KEY for live runs")
    if not args.out:
        args.out = (
            Path("runs/earbuds")
            / ("live" if args.model else "offline")
            / f"{args.split}-{args.budget}"
        )
    args.out.mkdir(parents=True, exist_ok=True)
    manifest = LABEL / "checksums.txt"
    for line in manifest.read_text().splitlines():
        digest, path = line.split()
        if sha(Path(path)) != digest:
            raise ValueError("Snapshot mismatch: " + path)
    products = list(read(DATA / "listings.jsonl"))
    index = BM25([dict(r, rid=r["source_id"]) for r in read(DATA / "reviews.jsonl")])
    summary = {
        "model": args.model or "offline-lexicon",
        "budget": args.budget,
        "snapshot": sha(manifest),
        "splits": {},
    }
    lines = [
        "# Earbuds v1 · " + summary["model"],
        f"\nKnown evidence sets recovered, review cap {args.budget}. Retrieval only.\n",
        "|Split|Eligible|Whole|Multi|Requirements|Requirements vs Multi W/L/T|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for split in ["dev", "test", "joint"] if args.split == "all" else [args.split]:
        print("Running", split, flush=True)
        rows = [
            retrieve(row, index, products, args)
            for row in read(LABEL / split / "queries.jsonl")
        ]
        s = evaluate(split, rows, args.out)
        summary["splits"][split] = s
        cells = [
            split,
            s["eligible"],
            *s["recovered"].values(),
            "/".join(map(str, s["wins_losses_ties"]["requirements vs multi"])),
        ]
        lines.append("|" + "|".join(map(str, cells)) + "|")
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    report = "\n".join(lines) + "\n"
    (args.out / "report.md").write_text(report)
    print(report, args.out)


if __name__ == "__main__":
    main()
