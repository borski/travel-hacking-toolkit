#!/usr/bin/env python3
"""Schema checks for data/issuer-rules.json (offline).

The card-strategy skill quotes these rules and their confidence labels, so a
rule without a label, a source or a date is a defect, not a style issue.

Run with:
    python3 -m unittest discover -s scripts/tests
"""

import datetime
import json
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_FILE = os.path.join(_HERE, "..", "..", "data", "issuer-rules.json")
LABELS = {"VERIFIED": 0, "LIKELY": 1, "UNVERIFIED": 2}
RULE_TYPES = {"approval", "bonus", "portfolio"}


def _load():
    with open(_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def _iso(value):
    return datetime.date.fromisoformat(value)


class IssuerRulesSchemaTests(unittest.TestCase):
    def setUp(self):
        self.data = _load()

    def test_meta_has_freshness_fields(self):
        meta = self.data["_meta"]
        _iso(meta["last_updated"])
        self.assertIsInstance(meta["staleness_days"], int)

    def test_expected_issuers_present(self):
        for issuer in ("chase", "amex", "capital_one", "citi", "bilt"):
            self.assertIn(issuer, self.data["issuers"])

    def test_every_issuer_has_date_confidence_and_sources(self):
        for key, issuer in self.data["issuers"].items():
            with self.subTest(issuer=key):
                _iso(issuer["last_verified"])
                self.assertIn(issuer["confidence"], LABELS)
                self.assertTrue(issuer["sources"])
                for url in issuer["sources"]:
                    self.assertTrue(url.startswith("https://"), url)
                self.assertTrue(issuer["rules"])

    def test_every_rule_is_labeled(self):
        seen = set()
        for key, issuer in self.data["issuers"].items():
            for rule in issuer["rules"]:
                with self.subTest(rule=rule.get("id")):
                    self.assertNotIn(rule["id"], seen)
                    seen.add(rule["id"])
                    self.assertIn(rule["confidence"], LABELS)
                    self.assertIn(rule["type"], RULE_TYPES)
                    self.assertTrue(rule["rule"].strip())
                    self.assertTrue(rule["effect"].strip())

    def test_issuer_confidence_is_weakest_rule(self):
        for key, issuer in self.data["issuers"].items():
            weakest = max((r["confidence"] for r in issuer["rules"]), key=LABELS.get)
            self.assertEqual(issuer["confidence"], weakest, key)

    def test_verified_needs_an_issuer_source(self):
        # VERIFIED means read in the issuer's own terms. Spot-check Bilt.
        bilt = self.data["issuers"]["bilt"]
        if bilt["confidence"] == "VERIFIED":
            self.assertTrue(any("bilt.com" in s for s in bilt["sources"]))


if __name__ == "__main__":
    unittest.main()
