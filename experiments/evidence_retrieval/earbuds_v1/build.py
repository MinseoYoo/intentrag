"""Build a partial-judgment evidence retrieval benchmark without model calls."""

import hashlib
import json
import random
import re
from pathlib import Path

D = Path(__file__).parent
ROOT = Path("runs/earbuds")
DATA = ROOT / "corpus"
LABEL = D / "dataset"
DEV = {
    "pocket",
    "magnet",
    "lid",
    "indicator",
    "wireless",
    "usbc",
    "flight",
    "day",
    "week",
    "cable",
    "shower",
    "rain",
    "sweat",
    "gym",
    "book",
}


def read(path):
    with path.open() as f:
        for line in f:
            yield json.loads(line)


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for x in rows:
            print(json.dumps(x, ensure_ascii=False, separators=(",", ":")), file=f)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def catalog():
    for x in read(ROOT / "meta.jsonl"):
        pid = x["parent_asin"]
        text = x["title"] + " " + " ".join(x["features"])
        (ip,) = set(re.findall(r"\bIP[X56][4-8]", text.upper()))
        (bt,) = set(re.findall(r"Bluetooth\s*V?([45]\.\d)", text, re.IGNORECASE))
        yield {
            "product_id": pid,
            "source_id": "listing:" + pid,
            "source_type": "listing",
            "text": text,
            "ip": ip,
            "bluetooth": bt,
        }


def reviews():
    for n, x in enumerate(read(ROOT / "reviews.jsonl"), 1):
        if x["verified_purchase"]:
            yield {
                "product_id": x["parent_asin"],
                "asin": x["asin"],
                "source_id": f"review:{n}",
                "source_type": "verified_review",
                "text": x["text"],
            }


def build(corpus_only=False):
    products = {x["product_id"]: x for x in catalog()}
    assert len(products) == 32
    write(DATA / "listings.jsonl", products.values())
    write(DATA / "reviews.jsonl", reviews())
    docs = {x["source_id"]: x for x in read(DATA / "reviews.jsonl")}
    assert len(docs) == 33593
    if corpus_only:
        return
    refs = {
        t: (f"review:{n}", int(a), int(b))
        for t, n, a, b in (
            line.split() for line in (D / "witnesses.tsv").read_text().splitlines()
        )
    }
    topics = [line.split("\t") for line in (D / "topics.tsv").read_text().splitlines()]
    rng = random.Random(20261217)
    pairs = {"dev": [], "test": []}
    ips = sorted({p["ip"] for p in products.values()})
    versions = sorted({p["bluetooth"] for p in products.values()})
    missing = [
        (i, v)
        for i in ips
        for v in versions
        if not any(p["ip"] == i and p["bluetooth"] == v for p in products.values())
    ]
    for index, (topic, a, b) in enumerate(topics):
        rid, start, end = refs[topic]
        doc = docs[rid]
        assert 0 <= start < end <= len(doc["text"])
        pid = doc["product_id"]
        prod = products[pid]
        for variant in ("base", "paraphrase", "contrast"):
            ip, bt = prod["ip"], prod["bluetooth"]
            official = False
            if variant == "contrast":
                if index % 2:
                    ip, bt = rng.choice(
                        [z for z in missing if ip == z[0] or bt == z[1]] or missing
                    )
                else:
                    official = True
            experience = b if variant == "paraphrase" else a
            if variant == "paraphrase":
                query = f"{b} 구매 인증 후기가 있는 무선 이어폰을 찾고 있어. 판매 페이지에 블루투스 버전은 정확히 {bt}, 등급은 {ip}로 적힌 것만 보여줘."
            else:
                query = f"상품 설명에 등급 {ip}, 버전 Bluetooth {bt} 두 가지가 정확히 표기된 무선 이어폰 중 {a} 구매 인증 후기가 있는 제품을 찾아줘."
            if official:
                query += rng.choice(
                    [
                        " 제조사 공식 문서에서 이어폰 한쪽 무게도 확인돼야 해.",
                        " 제조사 공식 자료로 충전 케이스 크기도 확인해 줘. 필수야.",
                        " 제조사 공식 사양에서 케이스 배터리 용량까지 확인되는 것만 골라줘.",
                    ]
                )
            req = {"ip": ip, "bluetooth": bt, "experience": experience}
            if official:
                req["official"] = query.split(". ", 1)[1]
            judgments = {}
            for key, p in products.items():
                row = {
                    k: "met" if p[k] == req[k] else "violated"
                    for k in ("ip", "bluetooth")
                }
                row["experience"] = "met" if key == pid else "unjudged"
                if official:
                    row["official"] = "unknown"
                judgments[key] = row
            status = (
                "insufficient_evidence"
                if official
                else "no_match"
                if variant == "contrast"
                else "eligible"
            )
            qid = f"q{rng.getrandbits(48):012x}"
            label = {
                "qid": qid,
                "family": topic,
                "variant": variant,
                "status": status,
                "must": req,
                "judgments": judgments,
                "review_witness": {
                    "product_id": pid,
                    "source_id": rid,
                    "span": [start, end],
                },
                "sufficient_sets": [[prod["source_id"], rid]]
                if status == "eligible"
                else [],
            }
            pairs["dev" if topic in DEV else "test"].append(
                ({"qid": qid, "query": query}, label)
            )
    base = {x["family"]: x for _, x in pairs["test"] if x["variant"] == "base"}
    pairs["joint"] = []
    for line in (D / "joint.tsv").read_text().splitlines():
        a, b, query = line.split("\t")
        witnesses = [base[t]["review_witness"] for t in (a, b)]
        assert len({w["product_id"] for w in witnesses}) == 1
        qid = f"q{rng.getrandbits(48):012x}"
        query += " 구매 인증 후기만 근거로 써 줘. 서로 다른 후기여도 돼."
        label = {
            "qid": qid,
            "family": a + "+" + b,
            "variant": "joint",
            "status": "eligible",
            "must": {t: base[t]["must"]["experience"] for t in (a, b)},
            "review_witnesses": witnesses,
            "sufficient_sets": [sorted({w["source_id"] for w in witnesses})],
        }
        pairs["joint"].append(({"qid": qid, "query": query}, label))
    for split, rows in pairs.items():
        rng.shuffle(rows)
        for i, key in enumerate(["queries", "labels"]):
            write(LABEL / split / (key + ".jsonl"), [r[i] for r in rows])
    files = [*DATA.glob("*.jsonl"), *LABEL.glob("*/*.jsonl")]
    (LABEL / "checksums.txt").write_text(
        "".join(
            f"{sha(p)}  {p.resolve().relative_to(Path.cwd()).as_posix()}\n"
            for p in sorted(files)
        )
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-only", action="store_true")
    build(parser.parse_args().corpus_only)
