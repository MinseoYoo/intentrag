import unittest

from .oracle import ARMS, best_rank, record, summarize


class OracleTest(unittest.TestCase):
    def example(self, key, **ranks):
        q = {
            "query_id": key,
            "query": "q",
            "split": "train",
            "category": "cat",
            "query_type": "type",
            "target_product_id": "p",
        }
        return record(
            q, {"id": key, "ranks": dict.fromkeys(ARMS, 0) | ranks, "top10": {}}
        )

    def test_misses(self):
        self.assertEqual(best_rank(dict.fromkeys(ARMS, 0)), 0)
        self.assertEqual(self.example("x", dense=4)["target"], "unresolved")

    def test_shared(self):
        row = self.example("x", dense=3, expansion=1)
        self.assertEqual(row["target"], "dense")
        self.assertEqual(row["best"], 1)
        self.assertEqual(len(row["success"]), 2)
        s = summarize(
            [row, self.example("y", expansion=2), self.example("z", dense=11)]
        )
        self.assertEqual(s["planner_only_hits"], 1)
        self.assertEqual(s["unique"]["expansion"], 1)
        self.assertEqual(s["pairs"]["dense+expansion"], {"both": 1, "either": 2})
