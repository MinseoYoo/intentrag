"""Stream Amazon JSONL. A parent match only creates a verification task."""

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

import duckdb

from .download import FILES, REVISION

MODELS = ("WF-LS900N", "WF-1000XM4", "WF-C500")
NAME = re.compile(r"\b(linkbuds[ -]?s|wf[ -]?(ls900n|1000xm4|c500))\b", re.IGNORECASE)
ACCESSORY = re.compile(
    r"compatible with (?:sony|wf|linkbuds)|protective cover|replacement (?:ear ?)?tips|silicone case|case for|ear tips for|earpads for",
    re.IGNORECASE,
)
WIND = re.compile(r"\b(wind(y|s|noise)?|breeze)\b", re.IGNORECASE)
CALL = re.compile(
    r"\b(call(s|ing|er)?|phone|hear me|heard me|other end|my voice|microphone|mic)\b",
    re.IGNORECASE,
)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def records(path, stats, full, parents=None):
    h = hashlib.sha256()
    stats.update(rows=0, partial=0)
    with path.open("rb") as f:
        for i, line in enumerate(f, 1):
            h.update(line)
            if not line.endswith(b"\n") and not full:
                stats["partial"] += 1
                continue
            stats["rows"] += 1
            if parents is not None:
                # Only the pinned byte-identical release uses this fast path.
                marker = b'"parent_asin": "'
                at = line.rfind(marker)
                if at >= 0:
                    start = at + len(marker)
                    if line[start : start + 10] not in parents:
                        continue
            yield i, json.loads(line)
    stats["sha256"] = h.hexdigest()


def extract(meta, reviews, mapping, out, full=False, *, fixture=False):
    if full and not fixture:
        for key, path in [("meta", meta), ("reviews", reviews)]:
            if path.stat().st_size != FILES[key][1]:
                raise ValueError(f"{key}: incomplete release")
    out.mkdir(exist_ok=False, parents=True)
    stats = {
        "full": full,
        "origin": "fixture" if fixture else REVISION if full else "sample",
        "duplicates": 0,
        "mapping_status": {k: 0 for k in ("accept", "exclude", "hold", "unmapped")},
        "meta": {},
        "reviews": {},
        "mapping_sha256": hashlib.sha256(mapping.read_bytes()).hexdigest(),
    }
    with mapping.open() as f:
        decisions = {}
        for row in csv.DictReader(f):
            key = row["asin"], row["parent_asin"]
            if (
                not all(key)
                or key in decisions
                or row["model"] not in MODELS
                or not row["source"]
                or row["status"] not in ("accept", "exclude", "hold")
            ):
                raise ValueError(row)
            decisions[key] = row
    parents = {}
    with (out / "titles.jsonl").open("w") as titles:
        for i, m in records(meta, stats["meta"], full):
            title = m.get("title") or ""
            if NAME.search(title):
                pid = m["parent_asin"]
                if pid in parents:
                    raise ValueError(f"duplicate metadata {pid}")
                parents[pid] = title
                print(
                    json.dumps({"parent_asin": pid, "title": title, "line": i}),
                    file=titles,
                )
    approved = {}
    for key, row in decisions.items():
        title = parents.get(key[1], "")
        if row["status"] == "accept":
            normalized = re.sub("[ -]", "", title.lower()).replace(
                "linkbudss", "wfls900n"
            )
            if (
                ACCESSORY.search(title)
                or row["model"].lower().replace("-", "") not in normalized
            ):
                raise ValueError(f"check metadata {key}")
            approved[key] = row["model"]
    db = duckdb.connect()
    db.execute(
        "create table links(asin varchar,parent_asin varchar,model varchar,primary key(asin,parent_asin))"
    )
    if approved:
        db.executemany(
            "insert into links values (?,?,?)", [(*k, v) for k, v in approved.items()]
        )
    with (
        (out / "pool.jsonl").open("w") as pool,
        (out / "mentions.jsonl").open("w") as mentions,
    ):
        fast = {p.encode() for p in parents} if full and not fixture else None
        for i, r in records(reviews, stats["reviews"], full, fast):
            key = r["asin"], r["parent_asin"]
            text = (r.get("title") or "") + " " + (r.get("text") or "")
            if NAME.search(text):
                print(
                    json.dumps({"line": i, "asin": key[0], "parent_asin": key[1]}),
                    file=mentions,
                )
            if key[1] not in parents:
                continue
            author = digest(r["user_id"]) if r.get("user_id") else ""
            rid = digest(json.dumps([key, author, r.get("timestamp"), text]))
            print(
                json.dumps(
                    {
                        "rid": rid,
                        "line": i,
                        "asin": key[0],
                        "parent_asin": key[1],
                        "author": author,
                        "text": text,
                        "verified": r.get("verified_purchase"),
                        "candidate": bool(WIND.search(text) and CALL.search(text)),
                    }
                ),
                file=pool,
            )
    if full and not fixture:
        for key in FILES:
            if stats[key]["sha256"] != FILES[key][2]:
                raise ValueError(f"{key}: wrong checksum")
        stats["mentions_scope"] = "matching parents only"
    dest = out / "reviews.jsonl"
    if (out / "pool.jsonl").stat().st_size:
        db.execute(
            """create temp table pool as select * from read_json_auto(?,format='newline_delimited',convert_strings_to_integers=false)""",
            [str(out / "pool.jsonl")],
        )
        db.execute(
            """copy (select asin,parent_asin,count(*) as n from pool group by all order by 1,2) to ? (header, format csv)""",
            [str(out / "observed.csv")],
        )
        db.execute(
            """copy (select * from pool join links using(asin,parent_asin)
  qualify row_number() over(partition by rid order by line)=1 order by rid) to ? (format json)""",
            [str(dest)],
        )
        for asin, parent, n in db.sql(
            "select asin,parent_asin,count(*) from pool group by all"
        ).fetchall():
            status = decisions.get((asin, parent), {}).get("status", "unmapped")
            stats["mapping_status"][status] += n
        stats["duplicates"] = db.sql(
            "select count(*)-count(distinct rid) from pool join links using(asin,parent_asin)"
        ).fetchall()[0][0]
    else:
        dest.touch()
    db.close()
    stats.update(matching_titles=len(parents), accepted_pairs=len(approved))
    (out / "manifest.json").write_text(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("meta", "reviews", "out"):
        p.add_argument(name, type=Path)
    p.add_argument(
        "--mapping", type=Path, default=Path(__file__).with_name("models.csv")
    )
    p.add_argument("--full", action="store_true")
    print(extract(**vars(p.parse_args())))
