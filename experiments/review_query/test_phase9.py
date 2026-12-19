import unittest

from .phase9 import donors


class ControlTests(unittest.TestCase):
    def test_rotation(self):
        qs = [
            {
                "split": s,
                "category": c,
                "target_product_id": p,
                "source_review_id": s + c + p + r,
            }
            for s in "vt"
            for c in "ab"
            for p in "123"
            for r in "xy"
        ]
        mapping = donors(qs * 5)
        self.assertEqual(mapping, donors(qs[::-1]))
        self.assertEqual(set(mapping.values()), {q["source_review_id"] for q in qs})
        for a, b in mapping.items():
            self.assertEqual(a[:2], b[:2])
            self.assertNotEqual(a[2], b[2])

    def test_single_product(self):
        with self.assertRaises(ValueError):
            donors(
                [
                    {
                        "split": "test",
                        "category": "a",
                        "target_product_id": "1",
                        "source_review_id": "r",
                    }
                ]
            )
