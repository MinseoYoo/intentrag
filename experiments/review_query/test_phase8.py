import unittest

from .features8 import agreement, spread
from .phase8 import G, matched
from .rerank import reorder


class PhaseEight(unittest.TestCase):
    def test_score(self):
        self.assertEqual(spread([2, 2])[1], 0)
        self.assertEqual(agreement(["x"], ["y"])[0], 0)
        self.assertEqual(agreement(["x"], ["x"])[0], 1)

    def test_candidates(self):
        self.assertEqual(reorder(["p", "q", "r"], [1, 2, 2]), ["q", "r", "p"])
        with self.assertRaises(ValueError):
            reorder(["p", "p"], [1, 2])

    def test_matched(self):
        s = matched(
            [{"ranks": {"dense": 0, G: 1}}, {"ranks": {"dense": 3, G: 4}}], [G, "dense"]
        )
        self.assertEqual(s["expected_hits"], 1)
        self.assertEqual(s["observed_hits"], 2)
