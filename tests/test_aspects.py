import unittest

from pilot.sony.aspects import analyze, classify

MODEL = "WF-1000XM4"


class Aspects(unittest.TestCase):
    def test_cases(self):
        for a, t, d in [
            (
                "comfort",
                "I wore them for hours with no form of discomfort.",
                "positive",
            ),
            ("comfort", "They are not comfortable after hours of use.", "negative"),
            ("comfort", "They hurt. I used them for hours.", "candidate"),
            (
                "retention",
                "I have not tried running with them. They fall out.",
                "candidate",
            ),
            ("retention", "Secure enough not to fall out during exercise.", "positive"),
            ("battery", "I get 20 hours total with the case.", "candidate"),
            ("battery", "They last 7 hours per charge.", "duration"),
            ("battery", "The battery only lasts 2 hours.", "negative"),
            ("connection", "I selected the stable connection setting.", "candidate"),
            ("connection", "The earbuds disconnect constantly.", "negative"),
            ("connection", "They never disconnect.", "positive"),
            ("anc", "My AirPods have great ANC.", "candidate"),
            ("anc", "Noise cancelling is great. ANC is poor outdoors.", "mixed"),
            ("calls", "No one could hear me clearly.", "negative"),
            ("calls", "I could hear the caller clearly.", "candidate"),
            ("calls", "People can hear me clearly on calls.", "positive"),
        ]:
            with self.subTest(t=t):
                self.assertEqual(classify(t, a, MODEL)[0], d)

    def test_counts(self):
        r = {"rid": "x", "author": "u", "line": 1, "text": "Great ANC.", "model": MODEL}
        group = [
            r,
            r,
            dict(r, rid="y", line=2, text="ANC is terrible."),
            dict(r, rid="z", line=3, author=""),
        ]
        stats, queue = analyze(group)
        self.assertEqual(analyze(group[::-1]), (stats, queue))
        v = stats["anc"][MODEL]
        self.assertEqual((v["total"], v["matched"], v["authors"]), (3, 3, 1))
        self.assertTrue(v["opposing_reviews"])
        with self.assertRaises(ValueError):
            analyze([r, dict(r, author="v")])


class Search(unittest.TestCase):
    def test_ranking(self):
        from experiments.evidence_search import BM25

        docs = [
            {"rid": str(i), "text": t}
            for i, t in enumerate(["ear ear", "ear pad", "ear pad", "pad pad"])
        ]
        for data in (docs, docs[::-1]):
            index = BM25(data)
            self.assertEqual([x["rid"] for x in index.rank("EAR")], ["0", "1", "2"])
            self.assertEqual(index.rank("missing"), [])

    def test_environment_filters(self):
        for a, t, d in [
            ("battery", "Battery life averages 5-6h on AAC.", "duration"),
            ("retention", "They dont fall out during workouts.", "positive"),
            ("connection", "I disconnected them manually.", "candidate"),
            ("comfort", "My XM 4 earbuds hurt after hours.", "candidate"),
        ]:
            self.assertEqual(classify(t, a, "WF-C500")[0], d)

    def test_model_scope(self):
        from experiments.evidence_search import MODELS, QUERIES, evaluate

        reviews = []
        labels = []
        for a, q in QUERIES.items():
            for model in MODELS:
                for sign in ("positive", "negative"):
                    i = len(reviews)
                    reviews.append(
                        {"line": i, "model": model, "text": q, "rid": str(i)}
                    )
                    labels.append(
                        {"aspect": a, "model": model, "decision": sign, "line": i}
                    )
        runs = evaluate(reviews, labels)["runs"]
        self.assertEqual(runs["by_model"]["metrics"]["5"]["both"], 9)
        for c in runs["by_model"]["cases"]:
            self.assertTrue(all(reviews[i]["model"] == c["model"] for i in c["top20"]))
        with self.assertRaises(ValueError):
            evaluate(reviews, labels[:-1])
