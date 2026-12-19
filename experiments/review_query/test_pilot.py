import unittest

from .build import grams, near
from .generate import TYPES, validate


class Checks(unittest.TestCase):
    def test_near(self):
        a = "this is a fairly long original review of a headset"
        self.assertTrue(near(grams(a, 4), grams(a + " quite long", 4)))
        self.assertFalse(near(grams(a, 4), grams("other unconnected short text", 4)))

    def test_generation(self):
        product = {
            "title": "TestBrand ZK100",
            "product_id": "B123",
            "brand": "TestBrand",
        }
        review = {"text": "I use this keyboard at my office every morning"}
        v = {t: "a keyboard for " + t for t in TYPES}
        v["evidence"] = "at my office"
        validate(v, review, product)
        for invalid in [
            "testbrand keyboard for work",
            "zk100 keyboard for work",
            "this keyboard at my office every morning",
            v["complex"],
        ]:
            with self.assertRaises(ValueError):
                validate({**v, "implicit": invalid}, review, product)
