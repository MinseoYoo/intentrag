import unittest

from .compare import paired
from .metrics import fuse, metrics
from .plans import batches, validate


class PhaseFive(unittest.TestCase):
    def test_grouping(self):
        qs = [
            {"split": s, "target_product_id": p, "query_id": i}
            for s in ["test", "train"]
            for p in range(20)
            for i in range(2)
        ]
        output = list(batches(qs))
        self.assertEqual(sum(map(len, output)), len(qs))
        for batch in output:
            self.assertEqual(len({r["split"] for r in batch}), 1)
            self.assertEqual(len({r["target_product_id"] for r in batch}), 10)

    def test_reject_duplicate_facets(self):
        with self.assertRaises(ValueError):
            validate(
                {"0": {"rewrite": "a", "expand": "b", "facets": ["x", "x"]}}, ["0"]
            )

    def test_ranks(self):
        self.assertEqual(fuse(["a", "b"], ["c", "b"]), ["b", "a", "c"])
        self.assertEqual(metrics([0, 1, 3, 4])["hit@3"], 0.5)

    def test_paired(self):
        samples = [
            ({"category": "x", "target_product_id": "p"}, {"g": k, "h": 2})
            for k in [0, 2]
        ]
        self.assertEqual(paired(samples, "g", "h")["ci95"], [-0.5, -0.5])
