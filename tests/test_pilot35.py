"""Evaluation invariants and transport accounting without external API calls."""

import copy
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from experiments.evidence_pilot35 import (
    API,
    ARMS,
    GROUPS,
    PRE_FORMAT_FIX_SHA,
    StopRun,
    check_manifest,
    grade,
    label_reference,
    normalize_reference,
    quote_choices,
    read,
    reconstruct_reference,
    save,
    summarize,
    validate_reference,
)
from experiments.pilot35_cases import PRODUCTS, make_cases


def answers(*products, status="ready"):
    return [{"status": status, "recommendations": [{"product": p} for p in products]}]


class Pilot35Tests(unittest.TestCase):
    def test_reference_repair_rejects_rewritten_quote_then_selects_exact_excerpt(self):
        initial = {
            "grades": dict(zip(PRODUCTS, (2, None, None))),
            "hard": dict(zip(PRODUCTS, ("pass", "unknown", "unknown"))),
            "complete": False,
            "evidence": [{"product": PRODUCTS[0], "source_id": "r", "quote": "they fit"}],
        }
        repaired = copy.deepcopy(initial)
        repaired["evidence"] = [{"quote_id": "q0000", "reason": "example of fit"}]
        pool = [{"source_id": "r", "product": PRODUCTS[0], "text": "these fit.<br />  Comfortable."}]
        with tempfile.TemporaryDirectory() as directory:
            api = MagicMock(folder=Path(directory))
            api.complete.side_effect = [json.dumps(initial), json.dumps(repaired)]
            api.usage.return_value = {"llm_calls": 2}
            result = label_reference(api, make_cases()[14], pool)
            self.assertEqual(api.complete.call_count, 2)
            self.assertEqual(result["evidence"][0]["quote"], pool[0]["text"])
            self.assertEqual([x["status"] for x in result["validation_attempts"]], ["rejected", "accepted"])
            self.assertEqual(read(Path(directory) / "reference-attempts/p35-15.json")[0]["attempt"], 0)

    def test_excerpt_selection_preserves_html_spacing_and_product(self):
        text = "these fit.<br />  They stay in. " + "x" * 600
        pool = [{"source_id": "review", "product": PRODUCTS[0], "text": text}]
        passages, lookup = quote_choices(pool)
        self.assertEqual("".join(x["text"] for x in passages[0]["adjacent_excerpts"]), text)
        ref = reconstruct_reference({"grades": {}, "evidence": [{"quote_id": "q0000", "reason": "matches context"}]}, lookup)
        self.assertIn(ref["evidence"][0]["quote"], text)
        self.assertEqual(ref["evidence"][0]["product"], PRODUCTS[0])
        with self.assertRaises(ValueError):
            reconstruct_reference({"grades": {}, "evidence": [{"quote_id": "missing", "reason": "invented"}]}, lookup)

    def test_reference_normalization_only_repairs_exact_scalars(self):
        original = {"grades": dict(zip(PRODUCTS, ("1", "null", "0")))}
        fixed = normalize_reference(original)
        self.assertEqual(fixed["grades"], dict(zip(PRODUCTS, (1, None, 0))))
        self.assertEqual(original["grades"][PRODUCTS[0]], "1")
        self.assertEqual(len(fixed["representation_normalizations"]), 3)
        for value in ("unknown", "1.5", "3", True, 1.0):
            unchanged = normalize_reference({"grades": {PRODUCTS[0]: value}})
            self.assertIs(type(unchanged["grades"][PRODUCTS[0]]), type(value))
            self.assertEqual(unchanged["grades"][PRODUCTS[0]], value)

    def test_parser_migration_preserves_manifest_and_rejects_other_changes(self):
        script = "experiments/evidence_pilot35.py"
        old = {"inputs": {script: PRE_FORMAT_FIX_SHA, "data": "same"}, "cases": "same"}
        new = {"inputs": {script: "new", "data": "same"}, "cases": "same"}
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            save(folder / "manifest.json", old)
            check_manifest(folder, new)
            self.assertEqual(read(folder / "manifest-before-reference-format-fix.json"), old)
            self.assertEqual(read(folder / "manifest.json"), old)
            changed = copy.deepcopy(new)
            changed["inputs"]["data"] = "different"
            with self.assertRaises(ValueError):
                check_manifest(folder, changed)
            save(folder / "reference-freeze.json", {})
            with self.assertRaises(ValueError):
                check_manifest(folder, new)

    def test_requests_have_no_product_names_and_have_balanced_groups(self):
        cases = make_cases()
        self.assertEqual(len({c["query"] for c in cases}), 35)
        self.assertEqual(Counter(c["group"] for c in cases), dict.fromkeys(GROUPS, 7))
        for case in cases:
            self.assertFalse(case["family_independent"])
            for token in ("XM4", "C500", "LinkBuds", "LS900N", *PRODUCTS):
                self.assertNotIn(token, case["query"])

    def test_empty_recommendation_fails_present_but_correct_no_match_has_no_hit(self):
        ref = make_cases()[0]["reference"]
        self.assertEqual(grade(ref, answers(status="insufficient_evidence"))["hit@2"], 0)
        ref = make_cases()[21]["reference"]
        result = grade(ref, answers(status="no_match"))
        self.assertIsNone(result["hit@2"])
        self.assertEqual(result["state_correct"], 1)

    def test_one_relevant_pick_pads_precision_and_recall_uses_catalog(self):
        ref = make_cases()[0]["reference"]
        result = grade(ref, answers(PRODUCTS[0]))
        self.assertEqual(result["hit@2"], 1)
        self.assertEqual(result["precision@2"], 0.5)
        self.assertAlmostEqual(result["recall@2"], 1 / 3)

    def test_unknown_does_not_become_irrelevant_or_zero_ndcg(self):
        ref = make_cases()[4]["reference"]
        result = grade(ref, answers(PRODUCTS[1]))
        for key in ("hit@2", "precision@2", "mrr@2", "ndcg@2", "recall@2"):
            self.assertIsNone(result[key])
        self.assertEqual(result["hard_unknown"], 1)
        self.assertEqual(result["hard_violations"], 0)

    def test_ranking_zero_grade_is_not_a_hard_violation(self):
        ref = make_cases()[30]["reference"]
        best = grade(ref, answers(PRODUCTS[0], PRODUCTS[1]))
        worst = grade(ref, answers(PRODUCTS[2], PRODUCTS[1]))
        self.assertEqual(best["ndcg@2"], 1)
        self.assertLess(worst["ndcg@2"], best["ndcg@2"])
        self.assertEqual(worst["hard_violations"], 0)
        self.assertEqual(worst["hit@2"], 1)

    def test_invalid_or_failed_output_cannot_win(self):
        ref = make_cases()[0]["reference"]
        with self.assertRaises(ValueError):
            grade(ref, answers(PRODUCTS[0], PRODUCTS[0]))
        with self.assertRaises(ValueError):
            grade(ref, answers("not-in-catalog"))
        self.assertEqual(grade(ref, answers(PRODUCTS[0]), "parse failure")["hit@2"], 0)

    def test_reference_needs_own_product_quotes_and_complete_labels(self):
        ref = {
            "grades": dict(zip(PRODUCTS, (2, None, None))),
            "hard": dict(zip(PRODUCTS, ("pass", "unknown", "unknown"))),
            "complete": False,
            "evidence": [{"product": PRODUCTS[0], "source_id": "r", "quote": "fit"}],
        }
        pool = [{"source_id": "r", "product": PRODUCTS[0], "text": "Good fit"}]
        validate_reference(ref, pool)
        wrong = copy.deepcopy(ref)
        wrong["evidence"][0]["product"] = PRODUCTS[1]
        with self.assertRaises(ValueError):
            validate_reference(wrong, pool)
        wrong = copy.deepcopy(ref)
        wrong["complete"] = True
        with self.assertRaises(ValueError):
            validate_reference(wrong, pool)

    def test_pairs_exclude_unknown_comparisons_and_keep_zero_results(self):
        ref = make_cases()[0]["reference"]
        success, failure = grade(ref, answers(PRODUCTS[0])), grade(ref, [])
        usage = {"llm_calls": 0, "input_tokens": 0, "output_tokens": 0}

        def arm(m):
            return {"metrics": m, "usage": usage, "seconds": 0.1,
                    "error": None, "index_scans": 0, "review_documents": 0}

        row = {"group": "scope", ARMS[0]: arm(failure), ARMS[1]: arm(success)}
        summary = summarize([row])["all"]
        self.assertEqual(summary["paired_hit@2"]["candidate_wins"], 1)
        self.assertEqual(summary["paired_hit@2"]["difference_pp"], 100)

    @patch("experiments.evidence_pilot35.HTTPSConnection")
    @patch("experiments.evidence_pilot35.settings")
    def test_cache_scoped_by_arm_and_spending_persists_across_resumes(self, config, connection):
        config.return_value = (urlsplit("https://example.invalid/v1"), "model", "secret")
        response = MagicMock(status=200)
        response.read.return_value = json.dumps({
            "usage": {"prompt_tokens": 10, "completion_tokens": 2},
            "choices": [{"message": {"content": "{}"}}],
        }).encode()
        connection.return_value.getresponse.return_value = response
        prompt = json.dumps({"task": "test"})
        with tempfile.TemporaryDirectory() as folder:
            api = API(Path(folder), 2, 100000)
            api.reset("baseline:p35-01")
            api.complete(prompt)
            api.reset("baseline:p35-01")
            api.complete(prompt)
            self.assertEqual(api.cache_hits, 1)
            api.reset("candidate:p35-01")
            api.complete(prompt)
            self.assertEqual(connection.call_count, 2)
            resumed = API(Path(folder), 2, 100000)
            self.assertEqual(resumed.total_calls, 2)
            resumed.reset("other")
            with self.assertRaises(StopRun):
                resumed.complete(prompt)
            self.assertNotIn("secret", (Path(folder) / "usage.jsonl").read_text())

    @patch("experiments.evidence_pilot35.HTTPSConnection")
    @patch("experiments.evidence_pilot35.settings")
    def test_transport_failure_is_not_silently_retried(self, config, connection):
        config.return_value = (urlsplit("https://example.invalid/v1"), "model", "secret")
        connection.return_value.request.side_effect = OSError("network unavailable")
        with tempfile.TemporaryDirectory() as folder:
            api = API(Path(folder), 10, 100000)
            for _ in range(2):
                with self.assertRaises(StopRun):
                    api.complete(json.dumps({"task": "test"}))
            self.assertEqual(connection.return_value.request.call_count, 1)
            self.assertEqual(api.total_calls, 1)


if __name__ == "__main__":
    unittest.main()
