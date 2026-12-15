import math
import re
from collections import Counter
from functools import lru_cache

QUERIES = {
    "comfort": "comfortable wear for hours all day hurt ears uncomfortable",
    "retention": "stay in ears fall out when running working out exercise gym",
    "connection": "bluetooth connection stable disconnects dropping connection issues",
}


def tokens(text):
    return re.findall(r"[a-z0-9]+", re.sub(r"<[^>]*>", " ", text.lower()))


class BM25:
    def __init__(self, reviews, k1=1.2, b=0.75, *, stem=False):
        self.tokenize = tokens
        if stem:
            import snowballstemmer

            stem_word = lru_cache(maxsize=50000)(
                snowballstemmer.stemmer("english").stemWord
            )
            self.tokenize = lambda text: [stem_word(word) for word in tokens(text)]
        self.k1 = k1
        self.b = b
        self.docs = []
        self.df = Counter()
        for row in reviews:
            counts = Counter(self.tokenize(row["text"]))
            self.docs.append((row, counts, counts.total()))
            self.df.update(counts.keys())
        self.avg = sum(n for _, _, n in self.docs) / len(self.docs) if self.docs else 0

    def rank(self, query):
        terms = {
            t: math.log(1 + (len(self.docs) - self.df[t] + 0.5) / (self.df[t] + 0.5))
            for t in self.tokenize(query)
        }
        scored = []
        if not self.avg:
            return scored
        for row, counts, n in self.docs:
            norm = self.k1 * (1 - self.b + self.b * n / self.avg)
            score = sum(
                idf * counts[t] * (self.k1 + 1) / (counts[t] + norm)
                for t, idf in terms.items()
                if counts[t]
            )
            if score > 0:
                scored.append((score, row))
        return [r for score, r in sorted(scored, key=lambda x: (-x[0], x[1]["rid"]))]


def allocate(ranked, ids, k):
    if not ids or k <= 0 or k % len(ids):
        raise ValueError("equal allocation requires a divisible budget and model IDs")
    remaining = dict.fromkeys(ids, k // len(ids))
    top = []
    for row in ranked:
        model = row["model"]
        if remaining.get(model, 0):
            top.append(row)
            remaining[model] -= 1
            if len(top) == k:
                break
    return top
