"""Phase 7: offline query-only policies. Use cached rankings only as outcomes."""

import json
import random
from collections import Counter
from statistics import mean

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier

from .benchmark import MODEL, REV
from .compare import paired
from .metrics import metrics
from .oracle import ARMS, DEST, record
from .plans import OUT, ROOT, frozen, rows, save, sha, write

TARGET = ROOT / "phase7"
PAID = set(ARMS[4:])


def load_data():
    oracle = json.loads((DEST / "oracle.json").read_text())
    if sha(OUT / "rankings.jsonl") != oracle["rankings_hash"]:
        raise ValueError("Phase 6 rankings mismatch")
    data = {k: [] for k in ("train", "validation", "test")}
    owners = {}
    for q, r in zip(frozen(), rows(OUT / "rankings.jsonl"), strict=True):
        row = record(q, r)
        if owners.setdefault(row["product"], row["split"]) != row["split"]:
            raise ValueError("Product leakage")
        data[row["split"]].append(row)
    for k, group in data.items():
        for saved, x in zip(rows(DEST / (k + ".jsonl")), group, strict=True):
            if any(
                saved[field] != x[field]
                for field in ("id", "query", "success", "target")
            ):
                raise ValueError("Label mismatch")
    return data, [oracle["train_selected"][str(n)]["arms"] for n in (3, 5, 8)]


def features(data):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(4)
    texts = {k: [x["query"] for x in group] for k, group in data.items()}
    tf = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit(texts["train"])
    model = SentenceTransformer(
        MODEL, revision=REV, device="cpu", local_files_only=True
    )
    return {
        "tfidf": {k: tf.transform(v) for k, v in texts.items()},
        "embedding": {
            k: model.encode(v, normalize_embeddings=True, show_progress_bar=False)
            for k, v in texts.items()
        },
    }, tf


def targets(train, arms):
    return np.array([[int(a in x["success"]) for a in arms] for x in train])


def decide(probs, arms, penalty):
    cost = np.array([float(a in PAID) for a in arms])
    return [arms[i] for i in np.argmax(probs - penalty * cost, axis=1)]


def rule(text, arms):
    n = len(text.split())
    return "bm25" if n <= 5 else "decomposition" if n >= 14 else "dense"


def evaluate(group, actions):
    r = [x["ranks"][a] for x, a in zip(group, actions, strict=True)]
    return {
        **metrics(r),
        "llm_share": mean(a in PAID for a in actions),
        "counts": Counter(actions),
    }


def fit(data, sets, features):
    actions = {"validation": {}, "test": {}}
    models = {}
    for split, items in actions.items():
        for a in ARMS:
            items["fixed/" + a] = [a] * len(data[split])
    for arms in sets:
        y = targets(data["train"], arms)
        mask = y.any(axis=1)
        for split, items in actions.items():
            rng = random.Random(42)
            items[f"random/{len(arms)}"] = [rng.choice(arms) for _ in data[split]]
            items[f"rule/{len(arms)}"] = [rule(x["query"], arms) for x in data[split]]
        for f, vec in features.items():
            base = LogisticRegression(max_iter=1000, random_state=42)
            single = base.fit(vec["train"][mask], y[mask].argmax(axis=1))
            multi = OneVsRestClassifier(
                LogisticRegression(max_iter=1000, random_state=42)
            ).fit(vec["train"], y)
            for split, items in actions.items():
                name = f"{f}/single/{len(arms)}"
                items[name] = [arms[i] for i in single.predict(vec[split])]
                models[name] = (single, arms)
                probs = multi.predict_proba(vec[split])
                for penalty in (0, 0.025, 0.05, 0.10):
                    name = f"{f}/multi/{len(arms)}/{penalty}"
                    items[name] = decide(probs, arms, penalty)
                    models[name] = (multi, arms)
    return actions, models


def select(val, names):
    return max(
        names, key=lambda n: (val[n]["hit@3"], -val[n]["llm_share"], val[n]["mrr"])
    )


def predict(texts):
    import joblib

    # Only load the artifact trained in this trusted local workspace.
    saved = joblib.load(TARGET / "router.joblib")
    model, arms = saved["model"], saved["arms"]
    name = saved["name"]
    if name.startswith("embedding/"):
        from sentence_transformers import SentenceTransformer

        encoder = SentenceTransformer(
            saved["embedding"],
            revision=saved["revision"],
            device="cpu",
            local_files_only=True,
        )
        x = encoder.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    else:
        x = saved["tfidf"].transform(texts)
    if "/single/" in name:
        return [arms[i] for i in model.predict(x)]
    return decide(model.predict_proba(x), arms, float(name.split("/")[-1]))


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--query")
    args = parser.parse_args()
    if args.query:
        print(predict([args.query])[0])
        return
    data, sets = load_data()
    TARGET.mkdir(exist_ok=True)
    features_by_name, tf = features(data)
    actions, models = fit(data, sets, features_by_name)
    val = {k: evaluate(data["validation"], v) for k, v in actions["validation"].items()}
    chosen = {
        "fixed": select(val, [k for k in val if k.startswith("fixed/")]),
        "learned": select(val, models),
    }
    for kind in ("random/", "rule/", "/single/", "/multi/"):
        chosen[kind.strip("/")] = select(
            val,
            [n for n in val if kind in n and (kind != "/multi/" or n.endswith("/0"))],
        )
    chosen["cost"] = select(
        val, [k for k in models if "/multi/" in k and not k.endswith("/0")]
    )
    save(TARGET / "selection.json", {"validation": val, "choices": chosen})
    import joblib

    model, arms = models[chosen["learned"]]
    joblib.dump(
        {
            "model": model,
            "arms": arms,
            "name": chosen["learned"],
            "tfidf": tf,
            "embedding": MODEL,
            "revision": REV,
        },
        TARGET / "router.joblib",
    )
    results = {k: evaluate(data["test"], v) for k, v in actions["test"].items()}
    replay = predict([x["query"] for x in data["test"]])
    if replay != actions["test"][chosen["learned"]]:
        raise ValueError("Saved model predictions differ")
    predictions = []
    pairs = []
    for i, x in enumerate(data["test"]):
        selected = {k: actions["test"][name][i] for k, name in chosen.items()}
        ranks = {k: x["ranks"][a] for k, a in selected.items()}
        pairs.append(
            ({"category": x["category"], "target_product_id": x["product"]}, ranks)
        )
        predictions.append({"id": x["id"], "actions": selected, "ranks": ranks})
    write(TARGET / "predictions.jsonl", predictions)
    report = {
        "choices": chosen,
        "test": results,
        "paired": paired(pairs, "learned", "fixed"),
        "vs_fixed": {k: paired(pairs, k, "fixed") for k in chosen if k != "fixed"},
        "uniform_expected": {
            str(len(arms)): mean(results["fixed/" + a]["hit@3"] for a in arms)
            for arms in sets
        },
        "hash": sha(OUT / "rankings.jsonl"),
        "oracle": metrics([x["best"] for x in data["test"]]),
    }
    save(TARGET / "report.json", report)
    for k, n in chosen.items():
        print(k, n, val[n]["hit@3"], results[n])
    print(report["paired"])


if __name__ == "__main__":
    main()
