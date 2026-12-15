import json
import unittest

from experiments.compound import A, B, D, M, Y, Z, clarify, execute, parse
from experiments.compound_run import TASKS, grade, reference, scope
from experiments.hypotheses import LIMITS, cases
from experiments.sony_mixed import C, L, X, resolve
from experiments.sony_routes import REFERENCE, Sony


class Compound(unittest.TestCase):
    def setUp(self):
        self.engine = Sony(
            json.loads(REFERENCE.read_text())["catalog"],
            [
                {
                    "rid": str(i),
                    "model": m,
                    "line": i,
                    "text": "comfortable running connection",
                }
                for i, m in enumerate([X, C, L] * 25)
            ],
        )

    def test_equivalent(self):
        for q, rules, filters, targets in TASKS:
            p = reference(rules, filters)
            for kind, body in [
                (
                    "graph",
                    {"rules": rules, "aspects": list(filters), "edges": list(p.edges)},
                ),
                ("flat", {"rules": rules, "filters": filters}),
            ]:
                r = grade(
                    self.engine,
                    (q, rules, filters, targets),
                    kind,
                    {"raw": json.dumps(body)},
                )
                self.assertTrue(r["ok"], q)
                self.assertLessEqual(r["rows"], 20)

    def test_empty_branch(self):
        p = reference([Z], {A: [Z], B: []})
        t = execute(self.engine, [C, L], p)
        self.assertEqual(t["reviews"][A], [])
        self.assertEqual(len(t["reviews"][B]), 10)
        self.assertEqual(t["calls"], 2)

    def test_wrong_edges(self):
        _q, rules, _, _ = TASKS[6]
        r = grade(
            self.engine,
            TASKS[6],
            "flat",
            {"raw": json.dumps({"rules": rules, "filters": {A: [Y], B: [M]}})},
        )
        self.assertFalse(r["ok"])
        self.assertEqual(r["off_target"], 20)
        self.assertEqual(len(r["missing_pairs"]), 2)

    def test_invalid(self):
        for raw in [
            '{"rules":[],"aspects":["comfort"],"edges":[["multipoint","comfort"]]}',
            '{"rules":[],"rules":[],"edges":[],"aspects":[]}',
            "null",
        ]:
            with self.assertRaises(ValueError):
                parse(raw, "graph")
        with self.assertRaises(ValueError):
            parse('{"rules":[],"filters":{"comfort":["multipoint"]}}', "flat")

    def test_old_limits_and_missing(self):
        for q, full, partial in [
            (LIMITS[0], reference([Y, M], {A: [Y, M]}), reference([M], {A: [M]})),
            (LIMITS[1], reference([], {B: [], D: []}), reference([], {B: []})),
        ]:
            self.assertTrue(clarify(q, partial))
            self.assertIsNone(clarify(q, full))
            t = execute(self.engine, resolve(q), full)
            self.assertEqual(sum(map(len, t["reviews"].values())), 20)
        r = grade(
            self.engine,
            TASKS[0],
            "flat",
            {"raw": json.dumps({"rules": [M], "filters": {A: [M]}})},
        )
        self.assertEqual(r["status"], "clarify")
        self.assertNotIn("trace", r)

    def test_old_cases(self):
        for q, rule, aspect, gate, ids, eligible in cases():
            rules = [rule] if rule else []
            filters = {aspect: rules if gate else []} if aspect else {}
            t = execute(self.engine, resolve(q), reference(rules, filters))
            if rule:
                self.assertEqual(set(t["catalog"][rule]), set(eligible))
            expected = {aspect: eligible if gate else ids} if aspect else {}
            self.assertTrue(scope(t, expected)["scope_ok"], q)
