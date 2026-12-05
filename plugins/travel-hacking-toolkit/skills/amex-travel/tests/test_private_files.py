#!/usr/bin/env python3
"""Offline tests: Amex session cookies are written owner-only (0600).

Run:
    python3 -m unittest discover -s skills/amex-travel/tests
"""

import importlib.util
import json
import os
import stat
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.join(_HERE, "..", "scripts", "search_flights.py")
_spec = importlib.util.spec_from_file_location("amex_search_flights_private", _SCRIPT)
sf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sf)


class FakeContext:
    def __init__(self, cookies):
        self._cookies = cookies

    def cookies(self):
        return self._cookies


class SaveCookiesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "profiles", "cookies.json")
        self._old_umask = os.umask(0o022)

    def tearDown(self):
        os.umask(self._old_umask)
        self._tmp.cleanup()

    def test_new_cookie_file_is_owner_only(self):
        sf.save_cookies(FakeContext([{"name": "a", "domain": ".americanexpress.com"}]), self.path)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        with open(self.path) as f:
            self.assertEqual(json.load(f)[0]["name"], "a")

    def test_existing_world_readable_file_is_tightened(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("[]")
        os.chmod(self.path, 0o644)
        sf.save_cookies(FakeContext([]), self.path)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_unreadable_cookie_file_is_skipped_not_fatal(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("not json")
        self.assertFalse(sf.inject_cookies(FakeContext([]), self.path))


if __name__ == "__main__":
    unittest.main()
