#!/usr/bin/env python3
"""Unit tests for scripts/best-card.py (offline, no network).

Every test passes its own wallet and valuations, so the results don't move when
data/points-valuations.json is refreshed or a user edits their local wallet.
The shipped data/merchant-categories.json and example files are tested too.

Run with:
    python3 -m unittest discover -s scripts/tests
"""

import datetime
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from contextlib import redirect_stdout

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "..", ".."))
_SCRIPT = os.path.join(_ROOT, "scripts", "best-card.py")
_spec = importlib.util.spec_from_file_location("best_card", _SCRIPT)
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

MERCHANTS = os.path.join(_ROOT, "data", "merchant-categories.json")
TODAY = datetime.date(2026, 12, 8)

VALUATIONS = {
    "_meta": {"last_updated": "2026-12-01", "staleness_days": 45},
    "credit_card_points": {
        "ur": {"name": "UR", "floor": 1.5, "ceiling": 2.0},
        "mr": {"name": "MR", "floor": 1.7, "ceiling": 2.2},
        "c1": {"name": "C1", "floor": 1.6, "ceiling": 1.8},
    },
    "airline_miles": {"delta": {"name": "Delta", "floor": 1.0, "ceiling": 1.2}},
    "hotel_points": {"marriott": {"name": "Marriott", "floor": 0.6, "ceiling": 0.75}},
}


def _card(card_id, program, earn, **extra):
    card = {"id": card_id, "name": card_id.title(), "points_program": program,
            "earn": earn, "verified": True, "last_verified": "2026-12-01",
            "verified_source": "test fixture"}
    card.update(extra)
    return card


def _wallet():
    return {
        "_meta": {"reverify_after_days": 30},
        "cards": [
            _card("travel2", "ur", {"dining": 3, "travel": 2, "other": 1},
                  portal_earn={"chase_travel": {"travel": 5}}),
            _card("grocer", "mr", {"groceries": 4, "dining": 4, "other": 1},
                  caps={"groceries": {"amount": 25000, "period": "calendar_year", "after_rate": 1}}),
            _card("flat2", "c1", {"other": 2},
                  portal_earn={"c1_travel": {"hotels": 10, "flights": 5}}),
            _card("quarterly", "ur", {"gas": 5, "other": 1},
                  caps={"gas": {"amount": 1500, "period": "quarter"}}),
        ],
    }


def _tax():
    return bc.Taxonomy(bc.load_json(MERCHANTS))


def _cpp():
    return bc.build_cpp_lookup(VALUATIONS)


def _by_id(rows):
    return {r["id"]: r for r in rows}


class _TempFiles(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.wallet_path = self._write("wallet.json", _wallet())
        self.val_path = self._write("valuations.json", VALUATIONS)

    def _write(self, name, data):
        path = os.path.join(self._tmp.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path

    def run_cli(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = bc.run(["--cards", self.wallet_path, "--valuations", self.val_path,
                         "--today", TODAY.isoformat(), *argv])
        return rc, buf.getvalue()


class ParentFallbackTests(unittest.TestCase):
    def setUp(self):
        self.tax = _tax()

    def test_travel_subcategories_chain_to_travel_then_other(self):
        for cat in ("flights", "hotels", "vacation_rentals", "car_rentals", "transit", "cruises"):
            self.assertEqual(self.tax.chain(cat), [cat, "travel", "other"], cat)

    def test_narrow_categories_fall_straight_to_other(self):
        for cat in ("streaming", "online_grocery", "ev_charging", "wholesale_clubs"):
            self.assertEqual(self.tax.chain(cat), [cat, "other"], cat)

    def test_every_category_ends_at_other(self):
        for cat in self.tax.categories:
            self.assertEqual(self.tax.chain(cat)[-1], "other")

    def test_general_travel_card_earns_travel_rate_on_hotels(self):
        rows = _by_id(bc.rank_cards("hotels", _wallet(), _cpp(), "floor", self.tax))
        self.assertEqual(rows["travel2"]["multiplier"], 2)
        self.assertEqual(rows["travel2"]["rate_key"], "travel")
        self.assertTrue(rows["travel2"]["fallback"])
        self.assertTrue(rows["travel2"]["is_bonus"])

    def test_flights_and_transit_also_use_travel_rate(self):
        for cat in ("flights", "transit", "car_rentals"):
            rows = _by_id(bc.rank_cards(cat, _wallet(), _cpp(), "floor", self.tax))
            self.assertEqual(rows["travel2"]["multiplier"], 2, cat)

    def test_explicit_subcategory_beats_parent(self):
        wallet = {"cards": [_card("x", "ur", {"travel": 2, "transit": 1, "other": 1})]}
        rows = bc.rank_cards("transit", wallet, _cpp(), "floor", self.tax)
        self.assertEqual(rows[0]["multiplier"], 1)
        self.assertEqual(rows[0]["rate_key"], "transit")

    def test_streaming_does_not_inherit_a_broad_rate(self):
        wallet = {"cards": [_card("x", "ur", {"travel": 3, "groceries": 3, "other": 1})]}
        rows = bc.rank_cards("streaming", wallet, _cpp(), "floor", self.tax)
        self.assertEqual(rows[0]["multiplier"], 1)
        self.assertFalse(rows[0]["is_bonus"])

    def test_card_without_other_defaults_to_1x(self):
        wallet = {"cards": [_card("x", "ur", {"dining": 3})]}
        rows = bc.rank_cards("gas", wallet, _cpp(), "floor", self.tax)
        self.assertEqual(rows[0]["multiplier"], 1)

    def test_ranking_is_by_value_not_multiplier(self):
        wallet = {"cards": [_card("hotel6", "marriott", {"hotels": 6, "other": 2}),
                            _card("mr4", "mr", {"hotels": 4, "other": 1})]}
        rows = bc.rank_cards("hotels", wallet, _cpp(), "floor", self.tax)
        self.assertEqual(rows[0]["id"], "mr4")  # 4 x 1.7 = 6.8 beats 6 x 0.6 = 3.6
        self.assertAlmostEqual(rows[0]["value_per_dollar"], 6.8)

    def test_unknown_program_sorts_last_with_no_value(self):
        wallet = {"cards": [_card("mystery", "nope", {"other": 5}),
                            _card("flat2", "c1", {"other": 2})]}
        rows = bc.rank_cards("other", wallet, _cpp(), "floor", self.tax)
        self.assertEqual(rows[-1]["id"], "mystery")
        self.assertIsNone(rows[-1]["value_per_dollar"])

    def test_cash_program_is_one_cent(self):
        wallet = {"cards": [_card("cash2", "cash", {"other": 2})]}
        rows = bc.rank_cards("dining", wallet, _cpp(), "floor", self.tax)
        self.assertAlmostEqual(rows[0]["value_per_dollar"], 2.0)

    def test_ceiling_mode_uses_ceiling(self):
        rows = _by_id(bc.rank_cards("dining", _wallet(), _cpp(), "ceiling", self.tax))
        self.assertAlmostEqual(rows["grocer"]["value_per_dollar"], 4 * 2.2)


class MerchantMatchingTests(unittest.TestCase):
    def setUp(self):
        self.tax = _tax()

    def cat(self, merchant):
        hit = self.tax.classify(merchant)
        return hit["category"] if hit else None

    def test_united_airlines_is_flights(self):
        self.assertEqual(self.cat("United Airlines"), "flights")
        self.assertEqual(self.cat("UNITED 0162345 HOUSTON"), "flights")

    def test_united_rentals_is_not_flights(self):
        self.assertEqual(self.cat("United Rentals"), "other")
        self.assertEqual(self.cat("UnitedHealthcare premium"), "other")

    def test_uber_eats_beats_uber(self):
        self.assertEqual(self.cat("Uber Eats"), "dining")
        self.assertEqual(self.cat("UBER   EATS order"), "dining")
        self.assertEqual(self.cat("Uber trip"), "transit")

    def test_costco_is_wholesale_and_costco_gas_is_gas(self):
        self.assertEqual(self.cat("Costco"), "wholesale_clubs")
        self.assertEqual(self.cat("Costco Gas #123"), "gas")
        self.assertIn("groceries", self.tax.classify("Costco")["note"])

    def test_word_boundaries_stop_substring_hits(self):
        self.assertEqual(self.cat("BP"), "gas")
        self.assertEqual(self.cat("BP #4411"), "gas")
        self.assertIsNone(self.cat("BPM Fitness"))
        self.assertIsNone(self.cat("Seashells by the shore"))
        self.assertEqual(self.cat("Shell Oil 5719"), "gas")

    def test_more_specific_names_win(self):
        self.assertEqual(self.cat("Amazon Fresh"), "online_grocery")
        self.assertEqual(self.cat("Amazon.com"), "online_retail")
        self.assertEqual(self.cat("Whole Foods Market"), "groceries")
        self.assertEqual(self.cat("Hotels.com"), "travel")
        self.assertEqual(self.cat("Southwest Gas utility"), "other")
        self.assertEqual(self.cat("Southwest Airlines"), "flights")

    def test_matching_is_case_insensitive(self):
        self.assertEqual(self.cat("mArRiOtT bonvoy"), "hotels")

    def test_unknown_merchant_returns_none(self):
        self.assertIsNone(self.cat("Zzyzx Widgets LLC"))

    def test_shipped_file_has_no_duplicate_names_and_valid_categories(self):
        data = bc.load_json(MERCHANTS)
        names = [n.lower() for g in data["merchants"] for n in g["names"]]
        self.assertEqual(len(names), len(set(names)))
        for group in data["merchants"]:
            self.assertIn(group["category"], data["categories"])
        self.assertIn("last_updated", data["_meta"])

    def test_duplicate_name_is_rejected(self):
        data = bc.load_json(MERCHANTS)
        data["merchants"].append({"category": "gas", "names": ["Starbucks"]})
        with self.assertRaises(bc.DataError):
            bc.Taxonomy(data)

    def test_unknown_parent_is_rejected(self):
        data = {"categories": {"other": {"parent": None}, "x": {"parent": "nope"}}}
        with self.assertRaises(bc.DataError):
            bc.Taxonomy(data)

    def test_parent_cycle_is_rejected(self):
        data = {"categories": {"other": {"parent": None},
                               "a": {"parent": "b"}, "b": {"parent": "a"}}}
        with self.assertRaises(bc.DataError):
            bc.Taxonomy(data)


class CapTests(unittest.TestCase):
    def setUp(self):
        self.tax = _tax()

    def rank(self, category, amount=None, spent=None):
        return _by_id(bc.rank_cards(category, _wallet(), _cpp(), "floor", self.tax,
                                    amount=amount, spent=spent))

    def test_without_spent_cap_is_a_note_only(self):
        row = self.rank("groceries", amount=500)["grocer"]
        self.assertEqual(row["multiplier"], 4)
        self.assertIn("--spent-ytd", row["cap_note"])
        self.assertFalse(row["cap"]["enforced"])

    def test_under_cap_keeps_bonus_rate(self):
        row = self.rank("groceries", amount=500, spent={"*": 1000})["grocer"]
        self.assertEqual(row["multiplier"], 4)
        self.assertIn("left under", row["cap_note"])

    def test_cap_reached_falls_to_after_rate(self):
        rows = self.rank("groceries", amount=100, spent={"*": 25000})
        self.assertEqual(rows["grocer"]["multiplier"], 1)
        self.assertIn("reached", rows["grocer"]["cap_note"])

    def test_crossing_cap_splits_earn(self):
        row = self.rank("groceries", amount=500, spent={"grocer": 24800})["grocer"]
        # $200 at 4x + $300 at 1x = 1,100 points on $500 = 2.2x
        self.assertAlmostEqual(row["multiplier"], 2.2)
        self.assertEqual(row["split"]["bonus_dollars"], 200)
        self.assertEqual(row["split"]["after_dollars"], 300)

    def test_cap_change_can_flip_the_winner(self):
        wallet = _wallet()
        before = bc.rank_cards("groceries", wallet, _cpp(), "floor", self.tax)
        after = bc.rank_cards("groceries", wallet, _cpp(), "floor", self.tax,
                              amount=100, spent={"grocer": 30000})
        self.assertEqual(before[0]["id"], "grocer")
        self.assertEqual(after[0]["id"], "flat2")

    def test_per_card_spent_only_hits_that_card(self):
        rows = self.rank("gas", amount=100, spent={"grocer": 99999})
        self.assertEqual(rows["quarterly"]["multiplier"], 5)

    def test_after_rate_defaults_to_base(self):
        rows = self.rank("gas", amount=50, spent={"quarterly": 1500})
        self.assertEqual(rows["quarterly"]["multiplier"], 1)
        self.assertIn("quarter", rows["quarterly"]["cap_note"])

    def test_string_cap_is_not_enforced(self):
        wallet = {"cards": [_card("x", "ur", {"dining": 3, "other": 1},
                                  caps={"dining": "3x up to $10k"})]}
        rows = bc.rank_cards("dining", wallet, _cpp(), "floor", self.tax,
                             amount=100, spent={"*": 50000})
        self.assertEqual(rows[0]["multiplier"], 3)
        self.assertEqual(rows[0]["cap_note"], "3x up to $10k")

    def test_parse_spent(self):
        self.assertEqual(bc.parse_spent(["1,200"]), {"*": 1200.0})
        self.assertEqual(bc.parse_spent(["Grocer=$300", "500"]), {"grocer": 300.0, "*": 500.0})
        with self.assertRaises(bc.DataError):
            bc.parse_spent(["abc"])
        with self.assertRaises(bc.DataError):
            bc.parse_spent(["-5"])


class PortalTests(_TempFiles):
    def setUp(self):
        super().setUp()
        self.tax = _tax()

    def test_portal_rates_listed_but_not_ranked_by_default(self):
        rows = _by_id(bc.rank_cards("hotels", _wallet(), _cpp(), "floor", self.tax))
        self.assertEqual(rows["flat2"]["multiplier"], 2)
        extra = bc.portal_only_rates("hotels", _wallet(), _cpp(), "floor", self.tax)
        found = {(p["card"], p["portal"]): p["multiplier"] for p in extra}
        self.assertEqual(found[("Flat2", "c1_travel")], 10)
        self.assertEqual(found[("Travel2", "chase_travel")], 5)

    def test_via_portal_ranks_portal_rate(self):
        rows = _by_id(bc.rank_cards("hotels", _wallet(), _cpp(), "floor", self.tax,
                                    via_portal="c1_travel"))
        self.assertEqual(rows["flat2"]["multiplier"], 10)
        self.assertEqual(rows["flat2"]["channel"], "c1_travel")
        self.assertEqual(rows["travel2"]["channel"], "swipe")

    def test_portal_category_fallback(self):
        rows = _by_id(bc.rank_cards("car_rentals", _wallet(), _cpp(), "floor", self.tax,
                                    via_portal="chase_travel"))
        self.assertEqual(rows["travel2"]["multiplier"], 5)  # car_rentals -> travel
        rows = _by_id(bc.rank_cards("dining", _wallet(), _cpp(), "floor", self.tax,
                                    via_portal="chase_travel"))
        self.assertEqual(rows["travel2"]["channel"], "swipe")  # portal has no dining rate

    def test_flat_portal_rate_covers_travel_only(self):
        card = _card("x", "ur", {"other": 1}, portal_earn={"p": 4})
        self.assertEqual(bc.portal_rate(card, "p", "hotels", self.tax), (4, "travel"))
        self.assertEqual(bc.portal_rate(card, "p", "dining", self.tax), (None, None))

    def test_shopping_portal_stack_math(self):
        rows = bc.rank_cards("online_retail", _wallet(), _cpp(), "floor", self.tax)
        stack = bc.stack_value(rows, 8, "mr", _cpp(), "floor")
        # best card flat2: 2 x 1.6 = 3.2, portal 8 x 1.7 = 13.6
        self.assertAlmostEqual(stack["card_value_per_dollar"], 3.2)
        self.assertAlmostEqual(stack["portal_value_per_dollar"], 13.6)
        self.assertAlmostEqual(stack["total_value_per_dollar"], 16.8)

    def test_unknown_portal_currency_errors(self):
        rows = bc.rank_cards("dining", _wallet(), _cpp(), "floor", self.tax)
        with self.assertRaises(bc.DataError):
            bc.stack_value(rows, 5, "not_a_program", _cpp(), "floor")

    def test_cli_stack_output(self):
        rc, out = self.run_cli("online_retail", "--amount", "100", "--portal-pct", "8",
                               "--portal-currency", "mr", "--portal-name", "Rakuten")
        self.assertEqual(rc, 0)
        self.assertIn("Stacked total", out)
        self.assertIn("16.80¢", out)
        self.assertIn("$16.80 back", out)


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        self.tax = _tax()

    def flags(self, wallet):
        return bc.freshness_flags(wallet, self.tax, _cpp(), TODAY)

    def test_fresh_verified_wallet_has_no_flags(self):
        self.assertEqual(self.flags(_wallet()), [])

    def test_unverified_card_is_flagged(self):
        wallet = {"cards": [_card("x", "ur", {"other": 1}, verified=False,
                                  verified_source="guess")]}
        flags = self.flags(wallet)
        self.assertEqual(len(flags), 1)
        self.assertIn("NOT verified", flags[0])
        self.assertIn("guess", flags[0])

    def test_stale_card_is_flagged(self):
        wallet = {"_meta": {"reverify_after_days": 30},
                  "cards": [_card("x", "ur", {"other": 1}, last_verified="2026-10-01")]}
        flags = self.flags(wallet)
        self.assertEqual(len(flags), 1)
        self.assertIn("68 days ago", flags[0])

    def test_threshold_boundary(self):
        ok = {"_meta": {"reverify_after_days": 7},
              "cards": [_card("x", "ur", {"other": 1}, last_verified="2026-12-01")]}
        self.assertEqual(self.flags(ok), [])

    def test_verified_without_date_is_flagged(self):
        wallet = {"cards": [_card("x", "ur", {"other": 1}, last_verified=None)]}
        self.assertIn("no valid last_verified", self.flags(wallet)[0])

    def test_schema_problems_are_flagged(self):
        wallet = {"cards": [_card("x", "nope", {"diningg": 3},
                                  caps={"diningg": {"amount": 1, "period": "fortnight"}})]}
        text = " ".join(self.flags(wallet))
        self.assertIn("unknown earn categories ignored: diningg", text)
        self.assertIn("no 'other' base rate", text)
        self.assertIn("has no valuation", text)
        self.assertIn("unknown period 'fortnight'", text)


class CliTests(_TempFiles):
    def test_json_output_shape(self):
        rc, out = self.run_cli("hotels", "--json", "--amount", "200")
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(data["category"], "hotels")
        self.assertEqual(data["category_chain"], ["hotels", "travel", "other"])
        self.assertEqual(data["reverify"], [])
        ranking = {r["id"]: r for r in data["ranking"]}
        self.assertEqual(data["ranking"][0]["id"], "flat2")  # 2 x 1.6 = 3.2 beats 2 x 1.5
        self.assertEqual(ranking["travel2"]["multiplier"], 2)
        self.assertEqual(ranking["travel2"]["rate_key"], "travel")
        for key in ("multiplier", "value_per_dollar", "rate_key", "channel", "cap", "unverified"):
            self.assertIn(key, data["ranking"][0])
        self.assertTrue(any(p["portal"] == "c1_travel" for p in data["portal_only"]))

    def test_json_merchant_block(self):
        rc, out = self.run_cli("--merchant", "Uber Eats", "--json")
        data = json.loads(out)
        self.assertEqual(data["category"], "dining")
        self.assertEqual(data["merchant"]["matched"], "uber eats")
        self.assertEqual(data["merchant"]["input"], "Uber Eats")

    def test_json_includes_stale_flags(self):
        wallet = _wallet()
        wallet["cards"][0]["last_verified"] = "2025-01-01"
        self.wallet_path = self._write("stale.json", wallet)
        rc, out = self.run_cli("dining", "--json")
        flags = json.loads(out)["reverify"]
        self.assertEqual(len(flags), 1)
        self.assertIn("Travel2", flags[0])

    def test_text_output_labels_fallback_and_spent(self):
        rc, out = self.run_cli("groceries", "--amount", "500", "--spent-ytd", "grocer=24800")
        self.assertEqual(rc, 0)
        self.assertIn("crosses cap", out)
        self.assertIn("$200.00 at 4x, $300.00 at 1x", out)
        rc, out = self.run_cli("flights")
        self.assertIn("2x (as travel)", out)

    def test_unknown_category_errors(self):
        with self.assertRaises(bc.DataError):
            self.run_cli("spaceflight")

    def test_unclassifiable_merchant_errors(self):
        with self.assertRaises(bc.DataError):
            self.run_cli("--merchant", "Zzyzx Widgets")

    def test_list_categories(self):
        rc, out = self.run_cli("--list-categories")
        self.assertIn("hotels", out)
        self.assertIn("travel -> other", out)

    def test_table_runs(self):
        rc, out = self.run_cli("--table")
        self.assertEqual(rc, 0)
        self.assertIn("Travel2", out)

    def test_portals_and_promos_fall_back_to_example(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = bc.run(["--portals", "--promos", "--stack",
                         os.path.join(_ROOT, "data", "earn-stack.example.json")])
        self.assertEqual(rc, 0)
        self.assertIn("Rakuten", buf.getvalue())
        self.assertIn("Promo sources", buf.getvalue())


class MissingFileTests(unittest.TestCase):
    def test_missing_default_wallet_gives_copy_hint(self):
        with unittest.mock.patch.object(bc, "WALLET_PATH", "/nonexistent/my-cards.local.json"):
            with self.assertRaises(bc.DataError) as ctx:
                bc.load_wallet(None)
        msg = str(ctx.exception)
        self.assertIn("cp ", msg)
        self.assertIn("my-cards.example.json", msg)
        self.assertIn("--cards", msg)

    def test_missing_explicit_wallet_names_the_path(self):
        with self.assertRaises(bc.DataError) as ctx:
            bc.load_wallet("/nonexistent/wallet.json")
        self.assertIn("/nonexistent/wallet.json", str(ctx.exception))

    def test_wallet_without_cards_errors(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"cards": []}, fh)
        self.addCleanup(os.unlink, fh.name)
        with self.assertRaises(bc.DataError):
            bc.load_wallet(fh.name)

    def test_cli_exit_code_and_stderr(self):
        proc = subprocess.run(
            [sys.executable, _SCRIPT, "dining", "--cards", "/nonexistent/wallet.json"],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("ERROR: wallet file not found", proc.stderr)
        self.assertEqual(proc.stdout, "")


class ShippedExampleTests(unittest.TestCase):
    def test_example_wallet_loads_and_ranks(self):
        tax = _tax()
        wallet = bc.load_wallet(os.path.join(_ROOT, "data", "my-cards.example.json"))
        cpp = bc.build_cpp_lookup(bc.load_json(os.path.join(_ROOT, "data", "points-valuations.json")))
        for card in wallet["cards"]:
            self.assertIn(card["points_program"], cpp, card["name"])
            self.assertIn("other", card["earn"], card["name"])
            for key in card["earn"]:
                self.assertIn(key, tax.parents, f"{card['name']}: {key}")
            self.assertFalse(card["verified"], "example cards must stay unverified")
        rows = bc.rank_cards("hotels", wallet, cpp, "floor", tax)
        self.assertTrue(all(r["value_per_dollar"] is not None for r in rows))
        flags = bc.freshness_flags(wallet, tax, cpp, TODAY)
        self.assertTrue(all("NOT verified" in f for f in flags))

    def test_example_files_have_meta(self):
        for name in ("my-cards.example.json", "earn-stack.example.json"):
            data = bc.load_json(os.path.join(_ROOT, "data", name))
            self.assertIn("last_updated", data["_meta"], name)


if __name__ == "__main__":
    unittest.main()
