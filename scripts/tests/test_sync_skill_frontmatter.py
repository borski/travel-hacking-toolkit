#!/usr/bin/env python3
"""Unit tests for assert_safe in scripts/sync-skill-frontmatter.py (offline).

assert_safe guards the values that get written into SKILL.md frontmatter
from skill-meta.tsv, so unquoted YAML stays parseable.

Run:
    python3 -m unittest discover -s scripts/tests
"""

import importlib.util
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.join(_HERE, "..", "sync-skill-frontmatter.py")
_spec = importlib.util.spec_from_file_location("sync_skill_frontmatter", _SCRIPT)
ssf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ssf)

assert_safe = ssf.assert_safe


class AssertSafeTests(unittest.TestCase):
    def test_happy_path(self):
        assert_safe("field_name", "valid value")
        assert_safe("field_name", "12345")
        assert_safe("field_name", "this_is_valid")
        assert_safe("field_name", "percentage%in%middle")
        assert_safe("field_name", "Often beats portals by 10-30%")

    def test_empty_inputs(self):
        assert_safe("field_name", "")
        assert_safe("field_name", None)

    def test_forbidden_chars_anywhere(self):
        for value in (
            "value:with:colon",
            'value"with"double"quotes',
            "value'with'single'quotes",
            "value`with`backticks",
        ):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "has unsafe chars"):
                    assert_safe("field_name", value)

    def test_forbidden_start_chars(self):
        for start_char in ["-", "?", "#", "&", "*", "!", "@", "%", ">", "|"]:
            with self.subTest(start_char=start_char):
                with self.assertRaisesRegex(ValueError, "starts with reserved YAML char"):
                    assert_safe("field_name", f"{start_char}value")

    def test_start_chars_allowed_mid_value(self):
        for char in ["-", "?", "#", "&", "*", "!", "@", "%", ">", "|"]:
            with self.subTest(char=char):
                assert_safe("field_name", f"value{char}middle")

    def test_trailing_space(self):
        with self.assertRaisesRegex(ValueError, "has trailing space"):
            assert_safe("field_name", "value with space ")
        assert_safe("field_name", " value with space")
        assert_safe("field_name", "value with  space")


if __name__ == "__main__":
    unittest.main()
