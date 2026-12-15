import json
import unittest

from intentrag.discovery import METHODS, Discovery
from tests.support import catalog_root

QUERY = "두 기기에 동시 연결은 꼭 되고 오래 껴도 편했으면 해."


def replay(prompt):
    request = json.loads(prompt)
    schema = request["output_schema"]["title"]
    if schema == "Plan":
        result = {
            "goals": [
                {
                    "purpose": "착용과 연결",
                    "search": "comfortable hours",
                    "requirements": [
                        {
                            "span": "두 기기에 동시 연결",
                            "role": "must",
                            "origin": "explicit",
                            "meaning": "동시 연결",
                            "predicate": "multipoint",
                        }
                    ],
                }
            ]
        }
    elif schema == "Hints":
        result = {"attributes": {"wear": "comfortable"}}
    elif schema == "Queries":
        result = {"queries": ["comfortable hours"]}
    elif schema == "Order":
        result = {"ids": request["inputs"][-1]}
    else:
        result = {
            "status": "ready",
            "explanation": "두 기기 동시 연결 지원",
            "recommendations": [
                {
                    "product": "sony.wf-1000xm4",
                    "reason": "동시 연결 지원",
                    "sources": ["src.xm4.multipoint"],
                }
            ],
        }
    return json.dumps(result)


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.root = catalog_root(self)
        self.engine = Discovery(self.root, replay, review_budget=2)

    def test_shared_pipeline(self):
        for method in METHODS:
            with self.subTest(method=method):
                state = self.engine.run(QUERY, method)
                self.assertEqual(state["answers"][0]["status"], "ready")
                self.assertEqual(len(state["sections"][0]["reviews"]), 2)
                if method == "intentrag":
                    self.assertEqual(state["sections"][0]["unknown"], ["sony.wf-c500"])

    def test_wrong_product_citation(self):
        state = self.engine.run(QUERY)
        for fact in state["sections"][0]["facts"]:
            if fact["source_id"] == "src.xm4.multipoint":
                fact["product_id"] = "sony.wf-c500"
        with self.assertRaisesRegex(ValueError, "citation"):
            self.engine.recommend(state)

    def test_hallucinated_span(self):
        with self.assertRaisesRegex(ValueError, "span"):
            self.engine.run("통화할 때 쓸 이어폰 추천")

    def test_no_match_is_preserved(self):
        engine = Discovery(
            self.root,
            lambda _: json.dumps(
                {
                    "status": "no_match",
                    "explanation": "All catalogue call durations are below 12 hours.",
                    "recommendations": [],
                }
            ),
        )
        section = engine.section("12-hour calls", ["call"], [], 2)
        result = engine.recommend(
            {
                "query": "12-hour calls",
                "interpretation": {},
                "sections": [section],
            }
        )
        self.assertEqual(result["answers"][0]["status"], "no_match")

    def test_longest_goal_accepts_valid_winner_in_first_group(self):
        from experiments.discovery_comparison import grade

        answer = {
            "answers": [
                {
                    "status": "ready",
                    "recommendations": [
                        {"product": "sony.wf-1000xm4", "sources": ["src.xm4.specs"]},
                        {"product": "sony.wf-c500", "sources": ["src.c500.specs"]},
                    ],
                }
            ]
        }
        self.assertTrue(grade(answer, "longest")["passed"])
        self.assertFalse(grade(answer, "multipoint")["passed"])

    def test_comparison_cites_other_named_products_with_own_evidence(self):
        payload = {
            "status": "ready",
            "explanation": "WF-1000XM4 is longer than WF-C500 and WF-LS900N.",
            "recommendations": [
                {
                    "product": "sony.wf-1000xm4",
                    "reason": "Longest official call time.",
                    "sources": ["src.xm4.specs", "src.c500.specs", "src.ls900n.specs"],
                }
            ],
        }
        engine = Discovery(
            self.root, lambda _: json.dumps(payload)
        )
        section = engine.section("call duration", ["call"], [], 2)
        state = {"query": "longest call", "interpretation": {}, "sections": [section]}
        self.assertEqual(engine.recommend(state)["answers"][0]["status"], "ready")
        payload["recommendations"][0]["sources"] = ["src.c500.specs"]
        with self.assertRaisesRegex(ValueError, "citation"):
            engine.recommend(state)
