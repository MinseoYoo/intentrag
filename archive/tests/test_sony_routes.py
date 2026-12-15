import unittest

from experiments.sony_routes import Sony, compare, parse


class SonyRouting(unittest.TestCase):
    def setUp(self):
        self.engine = Sony(
            {
                "A": {"line": 10, "multipoint_fields": [0], "first_available": "2021"},
                "B": {"line": 11, "multipoint_fields": [], "first_available": "2022"},
            },
            [
                {"model": m, "line": i, "rid": str(i), "text": "comfortable"}
                for i, m in enumerate("BA")
            ],
        )
        self.case = {"catalog_ids": ["A"], "aspect": "comfort"}
        self.plan = {
            "rule": "multipoint",
            "aspect": "comfort",
            "route": "parallel",
            "ids": [],
        }

    def test_empty_catalog_does_not_expand(self):
        self.engine.catalog["A"]["multipoint_fields"] = []
        trace = self.engine.run("sequential", [], "multipoint", "comfort")
        self.assertEqual(trace[1]["ids"], [])
        self.assertEqual(trace[1]["docs"], [])

    def test_implicit_and_explicit(self):
        results = compare(self.engine, set(), self.case, self.plan)
        self.assertEqual(results["intent"]["ranked_lines"], [1])
        self.assertEqual(results["direct"]["off_target"], 1)
        self.assertEqual(results["blocked"]["ranked_lines"], [0, 1])
        self.plan["ids"] = ["A"]
        results = compare(self.engine, set(), self.case, self.plan)
        self.assertEqual(results["blocked"]["ranked_lines"], [1])
        self.assertEqual(results["intent"]["route"], "parallel")
        self.assertEqual(
            self.engine.run("sequential", ["A"], "multipoint", "comfort", block=True)[
                1
            ]["ids"],
            ["A"],
        )

    def test_unknown_id_and_invalid_response(self):
        import json

        for raw in (
            "invalid",
            json.dumps(dict(self.plan, ids=["X"])),
            json.dumps(dict(self.plan, ids=["A", "A"])),
        ):
            with self.assertRaises(ValueError):
                parse(raw, self.engine.catalog)

    def test_query_grounding(self):
        from experiments.sony_routes import grounded_ids

        models = ["WF-C500", "WF-LS900N"]
        self.assertEqual(grounded_ids("wf-c500와 비교", models), ["WF-C500"])
        self.assertEqual(grounded_ids("WF-C500X, XWF-LS900N", models), [])
        self.assertEqual(grounded_ids("조건에 맞는 모델", models), [])
