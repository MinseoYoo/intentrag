import unittest

from .phase10 import evaluate, fit


class BudgetTests(unittest.TestCase):
    def test_oracle_and_random(self):
        group = [
            {"category": "a", "target_product_id": i, "score": s, "raw": a, "mean": b}
            for i, (s, a, b) in enumerate([(3, 4, 1), (2, 2, 5), (1, 2, 1), (0, 5, 6)])
        ]
        result = evaluate(group)
        self.assertEqual(sum(r["selected"] for r in group), 2)
        self.assertEqual(
            result["rates"],
            {"raw": 0.5, "mean": 0.5, "adaptive": 0.5, "random": 0.5, "oracle": 0.75},
        )

    def test_neighbours(self):
        model = fit([([i, 1], 1 if i < 40 else -1) for i in range(80)])
        self.assertEqual(model([0, 1]), 1)
        self.assertEqual(model([79, 1]), -1)
