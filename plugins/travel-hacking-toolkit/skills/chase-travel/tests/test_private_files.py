#!/usr/bin/env python3
"""Offline tests: Chase session data is written owner-only and captures are redacted.

Run:
    python3 -m unittest discover -s skills/chase-travel/tests
"""

import importlib.util
import json
import os
import stat
import sys
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(_HERE, "..", "scripts")


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_SCRIPTS, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sf = _load("chase_search_flights_private", "search_flights.py")
# record_search.py does `from search_flights import ...`, so the scripts dir
# must be importable while it loads.
sys.path.insert(0, _SCRIPTS)
try:
    rs = _load("chase_record_search", "record_search.py")
finally:
    sys.path.remove(_SCRIPTS)


def _mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


class FakeContext:
    def __init__(self, cookies):
        self._cookies = cookies

    def cookies(self):
        return self._cookies


class SaveCookiesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._tmp.name, "profiles", "cookies.json")
        self._old_umask = os.umask(0o022)  # the permissive default that caused 0644

    def tearDown(self):
        os.umask(self._old_umask)
        self._tmp.cleanup()

    def test_new_cookie_file_is_owner_only(self):
        sf.save_cookies(FakeContext([{"name": "a", "domain": ".chase.com"}]), self.path)
        self.assertEqual(_mode(self.path), 0o600)
        with open(self.path) as f:
            self.assertEqual(json.load(f)[0]["name"], "a")

    def test_existing_world_readable_file_is_tightened(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("[]")
        os.chmod(self.path, 0o644)
        sf.save_cookies(FakeContext([]), self.path)
        self.assertEqual(_mode(self.path), 0o600)

    def test_unreadable_cookie_file_is_skipped_not_fatal(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("not json")
        self.assertFalse(sf.inject_cookies(FakeContext([]), self.path))


class RedactHeadersTests(unittest.TestCase):
    def test_secret_headers_are_redacted(self):
        headers = {
            "Cookie": "session=abc",
            "set-cookie": "x=1",
            "Authorization": "Bearer t",
            "x-csrf-token": "c",
            "x-session-id": "s",
            "content-type": "application/json",
        }
        out = rs.redact_headers(headers)
        for key in ("Cookie", "set-cookie", "Authorization", "x-csrf-token", "x-session-id"):
            self.assertEqual(out[key], rs.REDACTED)
        self.assertEqual(out["content-type"], "application/json")

    def test_input_not_mutated(self):
        headers = {"cookie": "session=abc"}
        rs.redact_headers(headers)
        self.assertEqual(headers["cookie"], "session=abc")


class CaptureDirTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_umask = os.umask(0o022)

    def tearDown(self):
        os.umask(self._old_umask)
        self._tmp.cleanup()

    def test_capture_dir_is_private_and_not_tmp(self):
        target = os.path.join(self._tmp.name, "captures")
        path = rs.private_capture_dir(target)
        self.assertEqual(_mode(path), 0o700)
        self.assertFalse(rs.default_capture_dir().startswith("/tmp"))

    def test_capture_file_is_owner_only(self):
        path = os.path.join(rs.private_capture_dir(os.path.join(self._tmp.name, "c")), "cap.json")
        rs.write_private_json(path, {"requests": []})
        self.assertEqual(_mode(path), 0o600)


if __name__ == "__main__":
    unittest.main()
