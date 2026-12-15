import unittest

from experiments.blind_rating import check


class RatingContract(unittest.TestCase):
    def test_review_contract(self):
        item = {
            "index": 0,
            "target": "A",
            "model": "A",
            "text": "After running, they fell out.",
        }
        obj = {
            "index": 0,
            "relevance": 2,
            "polarity": "negative",
            "quote": "they fell out",
            "note": "Outcome during running.",
        }
        check(item, obj, True)
        for row, grade in [
            (dict(item, model="B"), obj),
            (item, dict(obj, quote="running ... out")),
            (item, dict(obj, relevance=0)),
            (item, dict(obj, index=1)),
        ]:
            with self.assertRaises(ValueError):
                check(row, grade, True)
        check(
            dict(item, model="B"),
            dict(obj, relevance=0, polarity="unknown", quote=""),
            True,
        )

    def test_claim_contract(self):
        item = {
            "id": "blind",
            "targets": {"retention": ["A"]},
            "citations": [{"line": 1, "model": "A", "aspect": "retention"}],
            "sources": {"1": "They fell out."},
        }
        claim = {
            "claim": "Did not stay put",
            "reason": "Direct observation",
            "model": "A",
            "aspect": "retention",
            "citations": [1],
            "verdict": "supported",
        }
        obj = {
            "id": "blind",
            "claims": [claim],
            "pairs": [
                {
                    "model": "A",
                    "aspect": "retention",
                    "state": "sufficient",
                    "reason": "Named outcome",
                }
            ],
        }
        check(item, obj, False)
        for grade in (
            dict(obj, claims=[dict(claim, citations=[2])]),
            dict(obj, claims=[dict(claim, model="B")]),
            dict(obj, pairs=[]),
            dict(obj, claims=[]),
        ):
            with self.assertRaises(ValueError):
                check(item, grade, False)
