#!/usr/bin/env python3
"""Offline unit tests for skills/southwest/scripts/search_fares.py.

Covers `build_url` (results-page URL for one-way, round-trip and points
searches) and the pre-Nov-2026 fallback parser `_legacy_parse_flight_block`.
search_fares.py imports patchright at module level, so a stub is put in
sys.modules when patchright isn't installed. No browser, no network.

Run:
    python3 -m unittest discover -s skills/southwest/tests
"""

import importlib.util
import os
import sys
import types
import unittest
from urllib.parse import parse_qs, urlparse

try:
    import patchright.sync_api  # noqa: F401
except ImportError:
    _stub = types.ModuleType("patchright")
    _stub_sync = types.ModuleType("patchright.sync_api")
    _stub_sync.sync_playwright = None
    _stub.sync_api = _stub_sync
    sys.modules.setdefault("patchright", _stub)
    sys.modules.setdefault("patchright.sync_api", _stub_sync)

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.join(_HERE, "..", "scripts", "search_fares.py")
_spec = importlib.util.spec_from_file_location("sw_search_fares", _SCRIPT)
sf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sf)


def _params(url):
    return parse_qs(urlparse(url).query, keep_blank_values=True)


class BuildUrlTests(unittest.TestCase):
    def test_oneway(self):
        url = sf.build_url("SJC", "DEN", "2026-05-15")
        parsed = urlparse(url)
        params = _params(url)
        self.assertIn("southwest.com", parsed.netloc)
        self.assertEqual(params["originationAirportCode"], ["SJC"])
        self.assertEqual(params["destinationAirportCode"], ["DEN"])
        self.assertEqual(params["departureDate"], ["2026-05-15"])
        self.assertEqual(params["tripType"], ["oneway"])
        self.assertEqual(params["fareType"], ["USD"])
        self.assertEqual(params["returnDate"], [""])

    def test_roundtrip(self):
        params = _params(sf.build_url("SJC", "DEN", "2026-05-15", "2026-05-18"))
        self.assertEqual(params["departureDate"], ["2026-05-15"])
        self.assertEqual(params["returnDate"], ["2026-05-18"])
        self.assertEqual(params["tripType"], ["roundtrip"])

    def test_points(self):
        params = _params(sf.build_url("SJC", "DEN", "2026-05-15", fare_type="POINTS"))
        self.assertEqual(params["fareType"], ["POINTS"])
        self.assertEqual(params["tripType"], ["oneway"])


class LegacyParseFlightBlockTests(unittest.TestCase):
    """The pre-Nov-2026 layout parser, kept as a fallback."""

    def test_cash(self):
        text = """
        # 123/456
        10:00AM
        1:30PM
        Nonstop
        3h 30m
        277 Dollars
        350 Dollars
        420 Dollars
        500 Dollars
        View seats
        """
        flight = sf._legacy_parse_flight_block(text)
        self.assertEqual(flight["flight_number"], "123/456")
        self.assertEqual(flight["depart_time"], "10:00AM")
        self.assertEqual(flight["arrive_time"], "1:30PM")
        self.assertEqual(flight["stops"], "Nonstop")
        self.assertEqual(flight["duration"], "3h 30m")
        self.assertEqual(flight["fares"]["Basic"], "$277")
        self.assertEqual(flight["fares"]["Choice Extra"], "$500")
        self.assertEqual(flight["fare_type"], "cash")

    def test_points(self):
        text = """
        # 789
        8:00AM
        11:00AM
        1 stop
        Change planes LAS
        3h 00m
        23,500 Points
        +$5.60
        30,000 Points
        +$5.60
        Unavailable
        Unavailable
        View seats
        """
        flight = sf._legacy_parse_flight_block(text)
        self.assertEqual(flight["flight_number"], "789")
        self.assertEqual(flight["stops"], "1 stop")
        self.assertEqual(flight["connection"], "LAS")
        self.assertEqual(flight["fares"]["Basic"], "23,500 pts +$5.60")
        self.assertEqual(flight["fare_type"], "points")

    def test_unavailable(self):
        text = """
        # 555
        1:00PM
        4:00PM
        Nonstop
        3h 00m
        Unavailable
        Unavailable
        Unavailable
        Unavailable
        View seats
        """
        flight = sf._legacy_parse_flight_block(text)
        self.assertEqual(flight["fares"]["Basic"], "Unavail")
        self.assertEqual(flight["fares"]["Choice"], "Unavail")

    def test_low_inventory(self):
        text = """
        # 111
        9:00AM
        12:00PM
        Nonstop
        3h 00m
        150 Dollars
        2 left
        View seats
        """
        flight = sf._legacy_parse_flight_block(text)
        self.assertIs(flight.get("low_inventory"), True)


if __name__ == "__main__":
    unittest.main()
