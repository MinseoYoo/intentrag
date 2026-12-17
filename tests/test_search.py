import unittest

from intentrag.search import BM25


class SearchTest(unittest.TestCase):
    def test_html_is_ignored_and_unrelated_reviews_are_not_returned(self):
        index = BM25(
            [
                {"rid": "a", "text": "<b>Comfortable</b> for hours."},
                {"rid": "b", "text": "Battery charging."},
            ]
        )
        self.assertEqual([r["rid"] for r in index.rank("COMFORTABLE hours")], ["a"])

    def test_equal_scores_have_stable_source_order(self):
        index = BM25([{"rid": name, "text": "comfortable"} for name in ("b", "a")])
        self.assertEqual([r["rid"] for r in index.rank("comfortable")], ["a", "b"])

    def test_empty_corpus_and_unmatched_query_return_no_evidence(self):
        self.assertEqual(BM25([]).rank("comfort"), [])
        self.assertEqual(BM25([{"rid": "r", "text": "battery"}]).rank("comfort"), [])

    def test_candidate_filter_preserves_global_order(self):
        index = BM25(
            [
                {"rid": "1", "product_id": "a", "text": "comfort"},
                {"rid": "2", "product_id": "a", "text": "battery"},
                {"rid": "3", "product_id": "b", "text": "comfort"},
                {"rid": "4", "product_id": "b", "text": "comfort"},
            ]
        )
        q = "comfort battery"
        expected = [r for r in index.rank(q) if r["product_id"] == "a"]
        self.assertEqual(index.rank(q, candidates={"a"}), expected)
        self.assertEqual(index.rank(q, candidates=set()), [])


if __name__ == "__main__":
    unittest.main()
