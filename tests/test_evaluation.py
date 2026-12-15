import csv
import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.benchmark import validate
from experiments.judge import FIELDS, score
from experiments.pool import prepare
from experiments.retrieval import fuse


class Judge(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.source = root / "r.jsonl"
        self.source.write_text(
            json.dumps({"line": 1, "model": "A", "rid": "r", "text": "never falls out"})
            + "\n"
        )
        self.report = root / "rank.json"
        self.report.write_text(
            json.dumps(
                {
                    "sha256": {
                        "r.jsonl": hashlib.sha256(self.source.read_bytes()).hexdigest()
                    },
                    "runs": {
                        "test": {
                            "cases": [
                                {"aspect": "retention", "model": "A", "top20": [1]}
                            ]
                        }
                    },
                }
            )
        )
        self.root = root / "blind"
        prepare(self.source, self.report, self.root)

    def write(self, name, *rows):
        with (self.root / (name + ".csv")).open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(FIELDS)
            w.writerows(rows)

    def read(self):
        return score(self.root, self.source, self.report)

    def test_missing(self):
        self.write("grader1")
        status = self.read()
        self.assertEqual(status["missing_rows"], [[0], []])
        self.assertEqual(status["pending"], [[0], [0]])
        self.assertIsNone(status["metrics"])

    def test_dispute(self):
        self.write("grader1", [0, 2, "positive", "never falls out", ""])
        self.write("grader2", [0, 1, "positive", "never falls out", ""])
        before = (self.root / "grader1.csv").read_bytes()
        self.assertEqual(self.read()["unresolved"], [0])
        self.write("consensus", [0, 2, "positive", "never falls out", ""])
        with self.assertRaises(ValueError):
            self.read()
        self.write("consensus", [0, 2, "positive", "never falls out", "joint review"])
        result = self.read()
        self.assertEqual(result["metrics"]["test"][5]["pooled_ndcg"], 1)
        self.assertEqual(result["initial_agreement"], 0)
        self.assertEqual(before, (self.root / "grader1.csv").read_bytes())

    def test_invalid(self):
        bad = [0, 2, "positive", "made up", ""]
        valid = [0, 0, "unknown", "", ""]
        for records in [
            [bad],
            [valid, valid],
            [[2, 0, "unknown", "", ""]],
            [[0, 3, "positive", "never", ""]],
        ]:
            self.write("grader1", *records)
            with self.assertRaises(ValueError):
                self.read()
        self.write("grader1", valid)
        self.write("grader2", valid)
        self.assertIsNone(self.read()["metrics"]["test"][5]["pooled_ndcg"])
        (self.root / "blind.jsonl").write_text("")
        with self.assertRaises(ValueError):
            self.read()

    def test_pool(self):
        dest = self.root.parent / "next"
        prepare(self.source, self.report, dest, self.root)
        self.assertEqual((dest / "crosswalk.csv").read_text().splitlines()[1], "0,0")
        with self.assertRaises(FileExistsError):
            prepare(self.source, self.report, dest)


class Benchmark(unittest.TestCase):
    def setUp(self):
        model = "WF-C500"
        self.docs = [
            {"line": i, "rid": str(i), "model": model, "text": "clear"} for i in (1, 2)
        ]
        self.questions = [
            {"id": i, "split": i, "text": i, "family": i, "source_id": i}
            for i in ["test", "dev"]
        ]
        self.gold = [
            {
                "id": k,
                "aspect": "retention",
                "kind": "single",
                "state": "present",
                "conditions": ["fit"],
                "allowed": [model],
                "rationale": "ok",
                "evidence": [{"rid": str(i), "model": model, "quote": "clear"}],
            }
            for i, k in enumerate(["test", "dev"], 1)
        ]

    def check(self, blocked=(), known=()):
        return validate(self.questions, self.gold, self.docs, blocked, known)

    def test_leakage(self):
        self.assertEqual(self.check()["n"], 2)
        with self.assertRaises(ValueError):
            self.check([1])
        with self.assertRaises(ValueError):
            self.check(known=["Te st!"])
        self.questions[0]["family"] = "dev"
        with self.assertRaises(ValueError):
            self.check()

    def test_evidence(self):
        self.gold[0]["evidence"][0]["rid"] = "2"
        with self.assertRaises(ValueError):
            self.check()
        self.gold[0]["evidence"][0]["quote"] = "no such quote"
        with self.assertRaises(ValueError):
            self.check()

    def test_mixed_objectives(self):
        first = self.gold[0].copy()
        ident = first.pop("id")
        second = {**first, "aspect": "connection"}
        self.gold[0] = {"id": ident, "objectives": [first, second]}
        report = self.check()
        self.assertEqual(report["n"], 2)
        self.assertEqual(sum(report["cells"].values()), 3)
        second["aspect"] = first["aspect"]
        with self.assertRaises(ValueError):
            self.check()
        second["aspect"] = "comfort"
        second["evidence"] = []
        with self.assertRaises(ValueError):
            self.check()

    def test_rrf(self):
        a, b, c = self.docs[0], self.docs[1], {"rid": "3"}
        self.assertEqual(fuse([a, b], [c, b]), [b, a, c])


class Binding(unittest.TestCase):
    def test_only_inferred_ids_change(self):
        from experiments.binding import replay

        facts = {
            "WF-1000XM4": {"multipoint_fields": [0], "first_available": "June 2021"},
            "WF-C500": {"multipoint_fields": [], "first_available": "July 2021"},
            "WF-LS900N": {"multipoint_fields": [1], "first_available": "July 2022"},
        }
        ranking = [{"line": i, "model": m} for i, m in enumerate(reversed(facts))]
        result = replay(facts, {"comfort": ranking}, set(), 2)
        for a, b in zip(result[::2], result[1::2], strict=True):
            self.assertEqual(a["off_target"], 0)
            self.assertEqual(a["catalog_ids"], b["catalog_ids"])
            if a["kind"] == "independent":
                self.assertEqual(a["ranked_lines"], b["ranked_lines"])
            else:
                self.assertEqual(b["review_ids"], [])
                self.assertEqual(b["off_target"], 1)

    def test_equal_budget_preserves_order_and_leaves_shortfalls_empty(self):
        from experiments.binding import allocate

        ranking = [{"line": i, "model": m} for i, m in enumerate("axbaabb")]
        ids = ["a", "b"]
        self.assertEqual(allocate(ranking, ids, 4), [ranking[i] for i in (0, 2, 3, 5)])
        self.assertEqual(allocate(ranking[:5], ids, 4), [ranking[i] for i in (0, 2, 3)])
        with self.assertRaises(ValueError):
            allocate(ranking, ids, 3)
