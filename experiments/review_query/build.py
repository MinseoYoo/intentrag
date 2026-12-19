import hashlib
import json
import random
import re
from collections import Counter, defaultdict

from intentrag.search import tokens

from .extract import ROOT, write
from .support import rows, save, sha


def norm(text):
    return " ".join(tokens(text))


def grams(text, n):
    t = tokens(text)
    return set(zip(*(t[i:] for i in range(n))))


def fingerprint(text):
    return hashlib.sha256(norm(text).encode()).hexdigest()


def near(a, b):
    return bool(a and b and len(a & b) >= 0.8 * min(len(a), len(b)))


def suitable(r):
    t = r["text"]
    if (
        not 45 <= len(t.split()) <= 180
        or r["rating"] < 4
        or not t.isascii()
        and len(re.findall("[a-zA-Z]", t)) < len(t) * 0.55
    ):
        return False
    if re.search(
        r"@|https?://|\d{7}|\b(returned|refund|disappointed|broke|avoid|terrible)\b",
        t,
        re.IGNORECASE,
    ):
        return False
    return bool(
        re.search(
            r"\b(for my|i use|i needed|i wanted|looking for|i bought|i purchased|i work|to use|i travel|on my|i carry|i wear|i play)\b",
            t,
            re.IGNORECASE,
        )
    )


def build(output=ROOT,exclude=()):
    pool = {p["product_id"]: p for p in rows(ROOT / "pool.jsonl")}
    groups = defaultdict(list)
    seen = set()
    with (ROOT / "verified.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            if len(r["text"].split()) < 12:
                continue
            key = fingerprint(r["text"])
            if key in seen:
                continue
            seen.add(key)
            groups[r["product_id"]].append(r)
    cats = defaultdict(list)
    used = set()
    for pid, p in pool.items():
        if pid in exclude: continue
        cat = p["category"]
        if cat == "monitors" and re.search(
            r"clean|lamp|light bar|backlight strip|magnifier|wipes|shelf|filter|privacy",
            p["title"],
            re.IGNORECASE,
        ):
            continue
        if len(cats[cat]) >= 20:
            continue
        reviews = sorted(groups[pid], key=lambda r: r["timestamp"])
        if len(reviews) < 50:
            continue
        boundary = reviews[int(0.8 * len(reviews))]["timestamp"]
        early = [r for r in reviews if r["timestamp"] < boundary]
        later = [r for r in reviews if r["timestamp"] >= boundary and suitable(r)]
        rng = random.Random(pid)
        rng.shuffle(later)
        rng.shuffle(early)
        if len(early) < 40:
            continue
        index = []
        for r in early:
            g = grams(r["text"], 4)
            if g and not any(near(g, h) for _, h in index):
                index.append((r, g))
            if len(index) == 40:
                break
        if len(index) < 40:
            continue
        chosen = []
        for r in later:
            if re.search(
                r"not impressed|would not buy|stopped working|nightmare returning|not recommend|waste of|not worth",
                r["text"],
                re.IGNORECASE,
            ):
                continue
            g = grams(r["text"], 4)
            if g and not any(near(g, h) for _, h in index + chosen):
                chosen.append((r, g))
            if len(chosen) == 2:
                break
        if len(chosen) != 2 or norm(p["title"]) in used:
            continue
        used.add(norm(p["title"]))
        cats[cat].append((p, index, chosen))
    print({k: len(v) for k, v in cats.items()})
    if len(cats) != 5 or min(map(len, cats.values())) != 20:
        raise ValueError("Insufficient eligible products")
    products = []
    retr = []
    source = []
    for cat, items in sorted(cats.items()):
        random.Random(42).shuffle(items)
        for i, (p, index, chosen) in enumerate(items):
            p["split"] = "train" if i < 12 else "validation" if i < 16 else "test"
            products.append(p)
            retr.extend(r for r, _ in index)
            source.extend(r for r, _ in chosen)
    for name, data in [
        ("products", products),
        ("retrieval_reviews", retr),
        ("generation_reviews", source),
    ]:
        write(output / (name + ".jsonl"), data)
    save(
        output / "manifest.json",
        {
            "raw": json.loads((ROOT / "raw.json").read_text()),
            "splits": Counter(p["split"] for p in products),
            "files": {
                k: sha(output / k)
                for k in [
                    "products.jsonl",
                    "retrieval_reviews.jsonl",
                    "generation_reviews.jsonl",
                ]
            },
        },
    )


if __name__ == "__main__":
    build()
