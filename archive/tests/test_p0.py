import json
import unittest
from collections import Counter
from types import SimpleNamespace

from archive.experiments.p0 import Search, decode, oracle, score, validate_archive
from archive.experiments.p0_design import GROUPS, KINDS, design, message
from experiments.compound import A, B, M
from experiments.compound_run import reference
from experiments.sony_mixed import C, L, X
from experiments.sony_routes import REFERENCE, Sony


class PairedBenchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = design()["rows"]
        reviews = [
            {
                "rid": str(i),
                "line": i,
                "text": "comfortable running connection",
                "model": m,
            }
            for i, m in enumerate([C, X, L] * 25)
        ]
        engine = Sony(json.loads(REFERENCE.read_text())["catalog"], reviews)
        cls.search = SimpleNamespace(
            engine=engine, examples=set(), rank=lambda aspects: reviews
        )
        cls.search.search = lambda ids, plan, mode: Search.search(
            cls.search, ids, plan, mode
        )

    def test_design(self):
        self.assertEqual(
            Counter(r["group"] for r in self.data), dict.fromkeys(GROUPS, 20)
        )
        self.assertEqual(set(Counter(r["family"] for r in self.data).values()), {2})
        for row in self.data:
            for k in KINDS:
                self.assertTrue(message(row["query"], k).endswith(row["query"]))
        archive = design()
        for row in archive["rows"]:
            row["responses"] = {
                k: {"model": "test", "prompt_sha256": row["prompts"][k]} for k in KINDS
            }
        validate_archive(archive)
        archive["rows"][0]["responses"]["graph"]["prompt_sha256"] = "other"
        with self.assertRaises(ValueError):
            validate_archive(archive)

    def test_oracle(self):
        stats = oracle(self.search, self.data)
        self.assertEqual(stats["full"]["ok"], 120)
        self.assertEqual(stats["full"], stats["sequential"])
        self.assertEqual(stats["shared_set_upper_bound"], 60)
        self.assertEqual(stats["global"]["ok"], 50)
        self.assertEqual(stats["no_edges"]["ok"], 30)

    def test_subquery(self):
        search = {"aspect": A, "conditions": [M]}
        obj = {"rules": [M], "searches": [search, {"aspect": B, "conditions": []}]}
        self.assertEqual(
            decode(json.dumps(obj), "decompose"), reference([M], {A: [M], B: []})
        )
        obj["searches"].append(search)
        with self.assertRaises(ValueError):
            decode(json.dumps(obj), "decompose")

    def test_scope_changes(self):
        a, b = self.data[60:62]
        p = reference(a["rules"], a["filters"])
        self.assertTrue(score(self.search, a, p)["ok"])
        bad = score(self.search, b, p)
        self.assertFalse(bad["ok"])
        self.assertTrue(bad["missing_pairs"])
        self.assertGreater(bad["off_target"], 0)
        self.assertEqual(score(self.search, a, None)["status"], "invalid")

    def test_indirect(self):
        task = self.data[80]
        plan = reference(task["rules"], task["filters"])
        self.assertEqual(score(self.search, task, plan)["status"], "clarify")
        self.assertTrue(score(self.search, task, plan, drop_extra=False)["ok"])

    def test_planner_and_outcome_audit(self):
        from archive.experiments.p0 import report
        from archive.experiments.p0_audit import outcome, paired_range

        archive = design()
        for row in archive["rows"]:
            queries = row["filters"]
            edges = [[r, a] for a, rs in queries.items() for r in rs]
            formats = {
                "graph": {"aspects": list(queries), "edges": edges},
                "flat": {"filters": queries},
                "decompose": {
                    "searches": [
                        {"aspect": a, "conditions": v} for a, v in queries.items()
                    ]
                },
            }
            row["responses"] = {
                k: {
                    "prompt_sha256": row["prompts"][k],
                    "raw": json.dumps({"rules": row["rules"], **spec}),
                    "model": "test",
                    "ms": 0,
                    "usage": {"input": 0, "output": 0},
                }
                for k, spec in formats.items()
            }
        data = report(self.search, archive)
        self.assertEqual(data["totals"]["graph"]["ok"], 100)
        self.assertEqual(data["totals"]["graph_raw"]["ok"], 120)
        self.assertEqual(data["totals"]["graph"]["silent_scope_errors"], 0)
        self.assertEqual(outcome(data["cases"][80]["graph"]), "clarify")
        self.assertEqual(outcome(data["cases"][60]["global"]), "wrong_scope")
        self.assertEqual(paired_range(data["cases"], "graph", "flat", 100), [0, 0])
        self.assertEqual(data["paired"]["decompose"]["ties"], 120)

    def test_exploratory_guard(self):
        from archive.experiments.p0_sensitivity import retain_if_no_cue

        plan = reference([M], {A: [M], B: []})
        self.assertEqual(
            retain_if_no_cue("멀티포인트가 있어야 오래 쓸 수 있어", plan), plan
        )
        self.assertEqual(retain_if_no_cue("운동 중 빠짐", plan), reference([], {B: []}))
