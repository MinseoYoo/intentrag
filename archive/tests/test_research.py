import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from archive.experiments.run import experiment
from archive.pilot.sony.compare import prepare, render, score
from archive.pilot.sony.tag import tag
from experiments.routes import Engine, grade
from pilot.sony.audit import audit, rows
from pilot.sony.extract import MODELS, extract


def write(path, items):
    path.write_text("".join(json.dumps(x) + "\n" for x in items))


class Sony(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "run"
        self.meta = self.base / "meta"
        self.reviews = self.base / "reviews"
        self.mapping = self.base / "map"
        write(
            self.meta,
            [
                {"parent_asin": "P" + str(i), "title": "Sony " + m}
                for i, m in enumerate(MODELS)
            ],
        )
        self.mapping.write_text(
            "model,asin,parent_asin,color,status,source\n"
            + "".join(
                f"{m},A{i},P{i},black,accept,mock\n" for i, m in enumerate(MODELS)
            )
        )
        records = [
            {
                "asin": f"A{i}",
                "parent_asin": f"P{i}",
                "user_id": str(j),
                "text": "walking in wind on call they could hear me clearly",
            }
            for i in range(2)
            for j in range(2)
        ]
        write(self.reviews, records + [records[0], dict(records[0], asin="other")])

    def load(self, full=True):
        return extract(
            self.meta, self.reviews, self.mapping, self.root, full, fixture=True
        )

    def label(self):
        audit(self.root)
        path = self.root / "labels.csv"
        with path.open() as f:
            values = list(csv.reader(f))
        with path.open("w") as f:
            w = csv.writer(f)
            w.writerow(values[0])
            for x in values[1:]:
                w.writerow(
                    x[:3] + ["yes", "yes", "send", "yes", "positive", "hear me clearly"]
                )
        return audit(self.root)

    def test_join_and_gate(self):
        self.assertEqual(self.load()["duplicates"], 1)
        self.assertEqual(audit(self.root)["pending"], 4)
        self.assertTrue(self.label()["ready"])

    def test_accessory(self):
        self.meta.write_text(self.meta.read_text().replace("Sony", "Case for Sony"))
        with self.assertRaises(ValueError):
            self.load()

    def test_author(self):
        self.reviews.write_text(
            self.reviews.read_text().replace(
                '"user_id": "1"', '"user_id": "0", "timestamp": 1'
            )
        )
        self.load()
        self.assertFalse(self.label()["ready"])

    def test_partial(self):
        with self.reviews.open("a") as f:
            f.write('{"bad')
        self.assertEqual(self.load(False)["reviews"]["partial"], 1)
        self.assertFalse(self.label()["ready"])
        with self.assertRaises(ValueError):
            prepare(self.root)

    def test_blinding(self):
        self.load()
        self.label()
        write(
            self.root / "tags.jsonl",
            [tag(r) for r in rows(self.root / "reviews.jsonl")],
        )
        write(
            self.root / "queries.jsonl",
            [
                {
                    "family": "x",
                    "id": 1,
                    "models": list(MODELS),
                    "conditions": ["wind"],
                    "text": "바람",
                }
            ],
        )
        write(
            self.root / "gold.jsonl",
            [{"id": 1, "allowed": [MODELS[0]], "state": "present"}],
        )
        prepare(self.root)
        self.assertEqual(len(rows(self.root / "blind.jsonl")), 2)
        for name in ["grader1", "grader2"]:
            write(
                self.root / (name + ".jsonl"),
                [
                    {
                        "index": i,
                        "screen": True,
                        "evidence": True,
                        "hit": True,
                        "violation": False,
                    }
                    for i in range(2)
                ],
            )
        self.assertEqual(score(self.root)["env"], [1, 1, 0])
        self.assertFalse(score(self.root)["advance"])
        (self.root / "gold.jsonl").write_text("")
        with self.assertRaises(ValueError):
            score(self.root)

    def test_direction(self):
        self.assertFalse(tag({"rid": "a", "text": "I can hear the caller"})["send"])
        self.assertFalse(tag({"rid": "a", "text": "no wind"})["wind"])

    def test_counter(self):
        q = {"models": ["A"], "conditions": ["wind"]}

        def review(i, text):
            return {"model": "A", "text": text, **tag({"rid": i, "text": text})}

        a = review("1", "they can hear me well")
        b = review("2", "wind they can hear me well")
        c = review("3", "wind they cannot hear me")
        self.assertEqual(render(q, [a, b], False)["state"], "unknown")
        self.assertEqual(render(q, [a, b], True)["state"], "present")
        self.assertEqual(render(q, [b, c], True)["state"], "unknown")
        self.assertEqual(render(q, [c], True)["state"], "absent")
        q["conditions"] = []
        self.assertEqual(render(q, [a, b], True), render(q, [a, b], False))

    def test_decision_and_violation(self):
        from archive.experiments.pilot_demo import demo

        out = self.base / "synthetic-test"
        self.assertTrue(demo(out)["advance"])
        root = out / "synthetic"
        index = next(
            i
            for i, (_, m) in enumerate(json.loads((root / "key.json").read_text()))
            if m == "env"
        )
        for name in ["grader1", "grader2"]:
            path = root / (name + ".jsonl")
            grades = rows(path)
            grades[index]["violation"] = True
            write(path, grades)
            self.assertFalse(score(root)["advance"])
        self.assertEqual(score(root)["disagreements"], [])
        self.assertEqual(score(root)["env"][2], 1)


class Routes(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path("experiments/demo.json").read_text())
        self.engine = Engine(self.data["products"])

    def test_ablation(self):
        for _, _, kind, q, _ in self.data["queries"]:
            normal = self.engine.run(q, "intent")
            blocked = self.engine.run(q, "intent", True, normal["route"])
            self.assertEqual(normal["trace"][0], blocked["trace"][0])
            if kind == "dependent":
                self.assertIsNone(blocked["trace"][1]["ids"])
            else:
                self.assertEqual(normal["trace"], blocked["trace"])

    def test_wrong_product(self):
        r = self.engine.run("A 가격", "catalog")
        r["trace"][0]["docs"] = [("CA", "B", 50000)]
        self.assertFalse(grade(r, "CA")["success"])

    def test_leakage(self):
        self.data["queries"][-1][1] = "d1"
        with self.assertRaises(ValueError):
            experiment(self.data)

    def test_experiment(self):
        report, logs = experiment(self.data)
        self.assertIsNone(report["recovery"])
        self.assertEqual(report["RQ2"]["wins"], 1)
        self.assertEqual(report["by_type"]["independent"]["binding"]["delta"], 0)
        self.assertTrue(
            all(
                x["calls"] <= 2 and sum(len(t["docs"]) for t in x["trace"]) <= 4
                for x in logs
            )
        )

    def test_positive_gap(self):
        self.data["queries"] = [
            r for r in self.data["queries"] if r[0] == "test" or r[2] == "catalog"
        ]
        report, _ = experiment(self.data)
        self.assertEqual(report["recovery"], 1)

    def test_wrong_value(self):
        r = self.engine.run("A 가격", "catalog")
        r["answer"]["CA"] = 300
        self.assertFalse(grade(r, "CA")["success"])
