import unittest

import numpy as np

from .router import decide, rule, select, targets


class RouterTests(unittest.TestCase):
    def test_multiple_and_unresolved(self):
        self.assertEqual(
            targets(
                [{"success": ["bm25", "dense"]}, {"success": []}], ["bm25", "dense"]
            ).tolist(),
            [[1, 1], [0, 0]],
        )

    def test_cost(self):
        scores = np.array([[0.3, 0.36]])
        arms = ["dense", "expansion"]
        self.assertEqual(decide(scores, arms, 0), ["expansion"])
        self.assertEqual(decide(scores, arms, 0.1), ["dense"])

    def test_tie(self):
        data = {
            k: {"hit@3": 0.25, "llm_share": i, "mrr": 0.3}
            for i, k in enumerate(["a", "b"])
        }
        self.assertEqual(select(data, ["b", "a"]), "a")

    def test_rule(self):
        self.assertEqual(
            [rule("x " * n, []) for n in (5, 6, 13, 14)],
            ["bm25", "dense", "dense", "decomposition"],
        )
