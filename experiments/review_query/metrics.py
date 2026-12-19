from statistics import mean


def metrics(ranks):
    return {
        **{f"hit@{k}": mean(0 < r <= k for r in ranks) for k in (1, 3, 5, 10)},
        "mrr": mean(1 / r if r else 0 for r in ranks),
    }


def fuse(a, b):
    scores = {}
    for order in (a, b):
        for i, pid in enumerate(order, 1):
            scores[pid] = scores.get(pid, 0) + 1 / (60 + i)
    return sorted(scores, key=lambda k: (-scores[k], k))
