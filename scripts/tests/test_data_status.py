#!/usr/bin/env python3
"""Unit tests for scripts/data_status.py (offline; no network).

Run with:
    python3 -m unittest discover -s scripts/tests
"""

import copy
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.join(_HERE, "..", "data_status.py")
_spec = importlib.util.spec_from_file_location("data_status", _SCRIPT)
ds = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ds)

TODAY = date(2026, 12, 5)


def _bonus(bonus_id, end):
    return {
        "id": bonus_id,
        "from_display": "Citi ThankYou Rewards",
        "to_display": "JAL",
        "bonus_pct": 30,
        "end_date_inclusive": end,
    }


def _bonus_data():
    return {
        "_meta": {"last_updated": "2026-10-19", "staleness_days": 7},
        "active_bonuses": [
            _bonus("ended_oct", "2026-10-31"),
            _bonus("ends_today", "2026-12-05"),
            _bonus("ends_later", "2027-01-15"),
            _bonus("no_end_date", None),
        ],
        "expired_recently": [_bonus("older", "2026-09-19")],
    }


class IsExpiredTests(unittest.TestCase):
    def test_past_end_date_is_expired(self):
        self.assertTrue(ds.is_expired(_bonus("a", "2026-10-31"), TODAY))

    def test_end_date_today_is_still_active(self):
        self.assertFalse(ds.is_expired(_bonus("a", "2026-12-05"), TODAY))

    def test_missing_end_date_is_not_expired(self):
        self.assertFalse(ds.is_expired(_bonus("a", None), TODAY))

    def test_unparseable_end_date_is_not_expired(self):
        self.assertFalse(ds.is_expired(_bonus("a", "end of month"), TODAY))


class CurrentBonusesTests(unittest.TestCase):
    def test_excludes_past_dated_entries(self):
        ids = [b["id"] for b in ds.current_bonuses(_bonus_data(), TODAY)]
        self.assertEqual(ids, ["ends_today", "ends_later", "no_end_date"])


class SweepExpiredTests(unittest.TestCase):
    def test_moves_expired_to_expired_recently(self):
        swept = ds.sweep_expired(_bonus_data(), TODAY)
        active_ids = [b["id"] for b in swept["active_bonuses"]]
        expired_ids = [b["id"] for b in swept["expired_recently"]]
        self.assertEqual(active_ids, ["ends_today", "ends_later", "no_end_date"])
        self.assertEqual(expired_ids, ["older", "ended_oct"])
        moved = swept["expired_recently"][-1]
        self.assertEqual(moved["end_date_inclusive"], "2026-10-31")
        self.assertIn("end date", moved["note"])

    def test_does_not_mutate_input(self):
        data = _bonus_data()
        before = copy.deepcopy(data)
        ds.sweep_expired(data, TODAY)
        self.assertEqual(data, before)

    def test_keeps_last_updated(self):
        # A sweep is not a refresh: the scrape date must stay honest.
        swept = ds.sweep_expired(_bonus_data(), TODAY)
        self.assertEqual(swept["_meta"]["last_updated"], "2026-10-19")

    def test_no_duplicate_when_id_already_expired(self):
        data = _bonus_data()
        data["expired_recently"].append(_bonus("ended_oct", "2026-10-31"))
        swept = ds.sweep_expired(data, TODAY)
        ids = [b["id"] for b in swept["expired_recently"]]
        self.assertEqual(ids.count("ended_oct"), 1)

    def test_nothing_to_sweep_returns_equal_data(self):
        data = _bonus_data()
        data["active_bonuses"] = [_bonus("ends_later", "2027-01-15")]
        self.assertEqual(ds.sweep_expired(data, TODAY), data)


class AgeReportTests(unittest.TestCase):
    def test_stale_when_older_than_limit(self):
        report = ds.age_report({"last_updated": "2026-03-21", "staleness_days": 45}, TODAY)
        self.assertEqual(report["age_days"], 259)
        self.assertEqual(report["ttl_days"], 45)
        self.assertTrue(report["stale"])

    def test_fresh_within_limit(self):
        report = ds.age_report({"last_updated": "2026-11-30", "staleness_days": 45}, TODAY)
        self.assertFalse(report["stale"])
        self.assertEqual(report["age_days"], 5)

    def test_default_limit_when_missing(self):
        report = ds.age_report({"last_updated": "2026-11-30"}, TODAY)
        self.assertEqual(report["ttl_days"], 90)

    def test_missing_date_counts_as_stale(self):
        report = ds.age_report({}, TODAY)
        self.assertTrue(report["stale"])
        self.assertIsNone(report["age_days"])

    def test_warning_line_shows_as_of_and_warning(self):
        report = ds.age_report({"last_updated": "2026-03-21", "staleness_days": 45}, TODAY)
        line = ds.format_age_line("points-valuations.json", report)
        self.assertIn("as of 2026-03-21", line)
        self.assertIn("259 days old", line)
        self.assertIn("MAY BE OUT OF DATE", line)

    def test_fresh_line_has_no_warning(self):
        report = ds.age_report({"last_updated": "2026-11-30", "staleness_days": 45}, TODAY)
        line = ds.format_age_line("points-valuations.json", report)
        self.assertIn("as of 2026-11-30", line)
        self.assertNotIn("OUT OF DATE", line)


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "transfer-bonuses.json"
        self.path.write_text(json.dumps(_bonus_data()))

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = ds.main(list(argv))
        return code, buf.getvalue()

    def test_bonuses_lists_only_current(self):
        code, out = self._run("bonuses", "--file", str(self.path), "--today", "2026-12-05")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual([b["id"] for b in payload["active_bonuses"]],
                         ["ends_today", "ends_later", "no_end_date"])
        self.assertEqual(payload["past_end_date_ids"], ["ended_oct"])
        self.assertTrue(payload["data_age"]["stale"])

    def test_bonuses_sweep_writes_file(self):
        code, _ = self._run("bonuses", "--file", str(self.path), "--today", "2026-12-05", "--sweep")
        self.assertEqual(code, 0)
        written = json.loads(self.path.read_text())
        self.assertNotIn("ended_oct", [b["id"] for b in written["active_bonuses"]])

    def test_age_prints_warning(self):
        code, out = self._run("age", str(self.path), "--today", "2026-12-05")
        self.assertEqual(code, 0)
        self.assertIn("as of 2026-10-19", out)
        self.assertIn("MAY BE OUT OF DATE", out)


if __name__ == "__main__":
    unittest.main()
