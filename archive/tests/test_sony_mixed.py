import json
import unittest

from experiments.sony_mixed import CASES, C, L, X, evaluate, parse, resolve
from experiments.sony_routes import REFERENCE, Sony


class Mixed(unittest.TestCase):
    def setUp(self):
        self.engine = Sony(
            json.loads(REFERENCE.read_text())["catalog"],
            [
                {
                    "rid": m,
                    "model": m,
                    "line": i,
                    "text": "comfortable running connection",
                }
                for i, m in enumerate([X, C, L])
            ],
        )

    def test_aliases(self):
        for q, _, _, _, ids, _ in CASES:
            self.assertEqual(resolve(q), ids)
        self.assertIsNone(resolve("WF-C500X"))
        self.assertEqual(resolve("LinkBuds S와 WF-LS900N"), [L])

    def test_conditional(self):
        self.assertEqual(
            self.engine.run("sequential", [C], "multipoint", "comfort", gate=True)[0][
                "docs"
            ],
            [],
        )
        trace = self.engine.run(
            "sequential", [C, X], "multipoint", "retention", gate=True
        )
        self.assertEqual(trace[1]["ids"], [X])
        self.assertEqual(
            len(self.engine.run("sequential", [], "listed_2023", "comfort", gate=True)),
            1,
        )
        self.assertEqual(
            self.engine.run("sequential", [L], "listed_2021", "comfort")[1]["ids"], [L]
        )

    def test_reject_composite(self):
        for rule in ({"a": 1}, "multipoint OR listed_2021", []):
            with self.assertRaises(ValueError):
                parse(
                    json.dumps(
                        {
                            "rule": rule,
                            "aspect": "comfort",
                            "gate": True,
                            "route": "sequential",
                        }
                    )
                )

    def test_reference_plans(self):
        for case in CASES:
            _, rule, aspect, gate, _, _ = case
            record = {
                "raw": json.dumps(
                    {
                        "rule": rule,
                        "aspect": aspect,
                        "gate": gate,
                        "route": "sequential",
                    }
                )
            }
            result = evaluate(self.engine, case, record)
            if result["status"] == "clarify":
                self.assertTrue(result["ok"])
            else:
                for run in result["runs"].values():
                    self.assertTrue(run["ok"], case)

    def test_block_preserves_user_scope(self):
        trace = self.engine.run(
            "sequential", [X, C], "multipoint", "comfort", gate=True, block=True
        )
        self.assertEqual(trace[1]["ids"], [X, C])
        self.assertNotIn(L, [doc[1] for doc in trace[1]["docs"]])

    def test_frozen_pairs(self):
        from experiments.hypotheses import cases

        for a, b in zip(cases()[:10:2], cases()[1:10:2], strict=True):
            self.assertEqual(a[1:3], b[1:3])
            self.assertEqual(a[4:], b[4:])
            self.assertEqual((a[3], b[3]), (True, False))
