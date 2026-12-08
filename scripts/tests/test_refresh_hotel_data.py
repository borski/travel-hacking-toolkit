#!/usr/bin/env python3
"""Unit tests for scripts/refresh-hotel-data.py write guards.

No network: the tests feed parsed KML folders straight into `refresh()` and
point it at a temporary data directory.

Run with either:
    python3 -m unittest discover -s scripts/tests
    python3 -m pytest scripts/tests
"""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

# Load refresh-hotel-data.py by path (hyphenated name, not importable directly).
_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.join(_HERE, "..", "refresh-hotel-data.py")
_spec = importlib.util.spec_from_file_location("refresh_hotel_data", _SCRIPT)
rhd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rhd)

FILES = ("fhr-properties.json", "thc-properties.json", "chase-edit-properties.json")


def _hotels(prefix, n):
    return [{"name": f"{prefix} hotel {i}"} for i in range(n)]


def _fhr_thc_folders(fhr_n, thc_n):
    folders = {}
    if fhr_n:
        folders["Fine Hotels + Resorts"] = _hotels("FHR", fhr_n)
    if thc_n:
        folders["The Hotel Collection"] = _hotels("THC", thc_n)
    return folders


def _chase_folders(n):
    return {"The Edit": _hotels("Edit", n)} if n else {}


class RefreshGuardTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        # Seed "existing" files with 100 properties each.
        for name in FILES:
            payload = {"_meta": {"count": 100}, "properties": _hotels(name, 100)}
            (self.data_dir / name).write_text(json.dumps(payload, indent=2) + "\n")
        self.before = {n: (self.data_dir / n).read_text() for n in FILES}

    def tearDown(self):
        self._tmp.cleanup()

    def _assert_untouched(self):
        for name in FILES:
            self.assertEqual((self.data_dir / name).read_text(), self.before[name], name)

    def _run(self, fhr, thc, chase, force=False):
        return rhd.refresh(
            _fhr_thc_folders(fhr, thc), _chase_folders(chase),
            data_dir=self.data_dir, dry_run=False, force=force,
        )

    def test_empty_results_refuse_write_and_exit_nonzero(self):
        code = self._run(0, 0, 0)
        self.assertNotEqual(code, 0)
        self._assert_untouched()

    def test_one_program_empty_refuses_all_writes(self):
        # FHR layer renamed -> 0, others healthy. Nothing should be written.
        code = self._run(0, 100, 100)
        self.assertNotEqual(code, 0)
        self._assert_untouched()

    def test_collapsed_count_refuses_write(self):
        # Chase Edit drops from 100 to 10 (below the 50% floor).
        code = self._run(100, 100, 10)
        self.assertNotEqual(code, 0)
        self._assert_untouched()

    def test_healthy_counts_write_all_files(self):
        code = self._run(95, 60, 120)
        self.assertEqual(code, 0)
        counts = {n: json.loads((self.data_dir / n).read_text())["_meta"]["count"] for n in FILES}
        self.assertEqual(counts, {
            "fhr-properties.json": 95,
            "thc-properties.json": 60,
            "chase-edit-properties.json": 120,
        })

    def test_force_overrides_regression_but_not_zero(self):
        self.assertEqual(self._run(100, 100, 10, force=True), 0)
        self.assertNotEqual(self._run(0, 100, 100, force=True), 0)

    def test_missing_existing_file_only_requires_nonzero(self):
        (self.data_dir / "thc-properties.json").unlink()
        self.assertEqual(self._run(100, 5, 100), 0)

    def test_dry_run_writes_nothing(self):
        code = rhd.refresh(
            _fhr_thc_folders(100, 100), _chase_folders(100),
            data_dir=self.data_dir, dry_run=True, force=False,
        )
        self.assertEqual(code, 0)
        self._assert_untouched()

    def test_threshold_is_named_constant(self):
        self.assertEqual(rhd.MIN_RATIO_OF_EXISTING, 0.5)


if __name__ == "__main__":
    unittest.main()
