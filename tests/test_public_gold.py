import unittest

from experiments.public_gold import bench, discovery


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case = dict(id="q", eligible=["b"], allowed=["a", "b"], status="ready",
                         required={"b": [["spec"], ["review1", "review2"]]},
                         complexity="combined", variant="original")
        self.answer = dict(first=["a", "b"], alternatives=[], status="ready",
                           evidence={"b": ["spec", "review2"]}, calls=2, tokens=50)

    def test_second_in_group(self):
        self.assertEqual(discovery.score(self.case, self.answer)["success"], 1)

    def test_wrong_product(self):
        self.answer["evidence"] = {"a": ["review1"], "b": ["spec"]}
        self.assertEqual(discovery.score(self.case, self.answer)["success"], 0)

    def test_negative_decisions(self):
        for status in ("no_match", "insufficient_evidence"):
            case = dict(self.case, status=status, eligible=[])
            answer = dict(self.answer, first=[], status=status)
            self.assertEqual(discovery.score(case, answer)["success"], 1)
            self.assertEqual(discovery.score(case, dict(answer, alternatives=["x"]))["success"], 0)

    def test_paired(self):
        runs = {"direct": {"q": dict(self.answer, evidence={})}, "planned": {"q": self.answer}}
        report = discovery.evaluate({"q": self.case}, runs, dict(calls=2, tokens=50))
        self.assertEqual(report["summary"]["all"]["planned"]["wins"], 1)
        with self.assertRaises(ValueError):
            discovery.evaluate({"q": self.case}, runs, dict(calls=1, tokens=50))
        with self.assertRaises(ValueError):
            discovery.evaluate({"q": self.case}, {"direct": {}}, dict(calls=2, tokens=50))

    def test_invalid_permutation(self):
        for ids in ([1, 1, 2], [1], [1, 3]):
            with self.assertRaises(ValueError):
                bench.ranking_ids({"candidates": [{"id": "1"}, {"id": "2"}]},
                                  dict(ranking=ids, abstain=True))
