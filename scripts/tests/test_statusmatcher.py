#!/usr/bin/env python3
"""Unit tests for scripts/statusmatcher.py (offline; no network).

The HTML under fixtures/statusmatcher/ is synthetic. It copies the page
structure of statusmatcher.com, not its content, so no report text from the
site is committed (its terms forbid reuse).

Run with:
    python3 -m unittest discover -s scripts/tests
"""

import argparse
import datetime as dt
import importlib.util
import io
import json
import os
import unittest
import unittest.mock
from contextlib import redirect_stdout

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.join(_HERE, "..", "statusmatcher.py")
_spec = importlib.util.spec_from_file_location("statusmatcher", _SCRIPT)
sm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sm)

FIXTURES = os.path.join(_HERE, "fixtures", "statusmatcher")
TODAY = dt.date(2026, 12, 8)
SINCE_12_MONTHS = TODAY - dt.timedelta(days=360)


def _fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


PAGES = {
    "/company/example-hotels": _fixture("company_page0.html"),
    "/company/example-hotels?page-to=1": _fixture("company_page1.html"),
    "/report/9003": _fixture("report.html"),
    "/report/9002": _fixture("report.html"),
}

TEST_SLUGS = {
    "example_rewards": {
        "name": "Example Rewards",
        "slug": "example-hotels",
        "kind": "hotel",
        "aliases": ["example", "example rewards"],
    },
}


class StubFetcher:
    """Serves fixture pages by path and records every request."""

    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def __call__(self, path, use_cache=True):
        self.calls.append(path)
        if path not in self.pages:
            raise sm.FetchError(f"{sm.BASE}{path} returned HTTP 404")
        return self.pages[path]


def _args(**overrides):
    base = {"pages": 3, "details": 0, "no_cache": True}
    base.update(overrides)
    return argparse.Namespace(**base)


class ParseCompanyTest(unittest.TestCase):
    def setUp(self):
        self.info, _ = sm.parse_company(PAGES["/company/example-hotels"])

    def test_program_name_and_title(self):
        self.assertEqual(self.info["page_title"], "Example Hotels")
        self.assertEqual(self.info["program"], "Example Rewards")

    def test_summary_current_wording(self):
        # "is most likely to <strong>Match</strong> a Status Match based on ..."
        self.assertEqual(
            self.info["into_summary"],
            {"most_likely": "Match", "count": 6, "total_reports": 8, "rate": 0.75},
        )

    def test_summary_older_wording(self):
        page = PAGES["/company/example-hotels"].replace(
            "</strong> a Status Match based", "</strong> Status based"
        )
        info, _ = sm.parse_company(page)
        self.assertEqual(info["into_summary"]["most_likely"], "Match")
        self.assertEqual(info["into_summary"]["total_reports"], 8)

    def test_request_block(self):
        self.assertEqual(
            self.info["request_links"],
            ["https://example.com/rewards", "mailto:match@example.com"],
        )
        self.assertEqual(self.info["tiers_offered"], ["Silver", "Gold"])
        self.assertIn("Ask to be granted", self.info["how_to_request"])

    def test_unrecognised_layout_fails_closed(self):
        with self.assertRaises(sm.FetchError):
            sm.parse_company("<html><body><h1>Maintenance</h1></body></html>")


class ParseItemsTest(unittest.TestCase):
    def test_to_list_items(self):
        frag = sm.section(PAGES["/company/example-hotels"], "report-list-to")
        items = sm.parse_items(frag)
        self.assertEqual([i["report_id"] for i in items], [9003, 9002, 9001])
        first = items[0]
        self.assertEqual(first["outcome"], "Match")
        self.assertEqual(first["from_program"], "Alpha Airways Club")
        self.assertEqual(first["to_program"], "Example Rewards")
        self.assertEqual(first["date"], "2026-11-20")
        self.assertEqual(first["url"], "https://statusmatcher.com/report/9003")
        # HTML entities are decoded
        self.assertIn("screenshot & an upcoming booking", first["snippet"])
        self.assertEqual(items[1]["outcome"], "Challenge")
        self.assertEqual(items[2]["outcome"], "Deny")

    def test_to_section_excludes_from_list(self):
        frag = sm.section(PAGES["/company/example-hotels"], "report-list-to")
        self.assertNotIn("/report/8002", frag)

    def test_from_list_items(self):
        frag = sm.section(PAGES["/company/example-hotels"], "report-list-from")
        items = sm.parse_items(frag)
        self.assertEqual([i["report_id"] for i in items], [8002, 8001])
        self.assertEqual({i["to_program"] for i in items}, {"Gamma Air Miles"})

    def test_missing_section(self):
        self.assertIsNone(sm.section("<html></html>", "report-list-to"))

    def test_parse_date(self):
        self.assertEqual(sm.parse_date("March 3, 2024"), dt.date(2024, 3, 3))
        self.assertIsNone(sm.parse_date("yesterday"))


class CompanyReportsTest(unittest.TestCase):
    def test_paginates_dedupes_and_filters_window(self):
        fetcher = StubFetcher(PAGES)
        info, items = sm.company_reports("example-hotels", "to", 3, SINCE_12_MONTHS, False, fetcher)
        self.assertEqual(info["program"], "Example Rewards")
        # page 2 was fetched (page 1 was all inside the window) ...
        self.assertEqual(fetcher.calls, ["/company/example-hotels", "/company/example-hotels?page-to=1"])
        # ... the duplicate 9001 was skipped and the 2024 report fell outside the window
        self.assertEqual([i["report_id"] for i in items], [9003, 9002, 9001])

    def test_all_time_keeps_old_reports(self):
        _, items = sm.company_reports("example-hotels", "to", 3, None, False, StubFetcher(PAGES))
        self.assertEqual([i["report_id"] for i in items], [9003, 9002, 9001, 9000])

    def test_max_pages_is_respected(self):
        fetcher = StubFetcher(PAGES)
        _, items = sm.company_reports("example-hotels", "to", 1, None, False, fetcher)
        self.assertEqual(fetcher.calls, ["/company/example-hotels"])
        self.assertEqual(len(items), 3)

    def test_from_direction_stops_without_next_link(self):
        fetcher = StubFetcher(PAGES)
        _, items = sm.company_reports("example-hotels", "from", 3, SINCE_12_MONTHS, False, fetcher)
        self.assertEqual(fetcher.calls, ["/company/example-hotels"])
        self.assertEqual([i["report_id"] for i in items], [8002, 8001])

    def test_bad_direction(self):
        with self.assertRaises(ValueError):
            sm.company_reports("example-hotels", "sideways", 1, None, False, StubFetcher(PAGES))


class ReportDetailsTest(unittest.TestCase):
    def test_tiers_and_text(self):
        d = sm.parse_report(PAGES["/report/9003"])
        self.assertEqual(d["from_tier"], "Gold")
        self.assertEqual(d["to_tier"], "Silver")
        self.assertTrue(d["text"].startswith("Synthetic text"))

    def test_missing_tiers(self):
        self.assertEqual(sm.parse_report("<html></html>"), {"error": "tiers not found on report page"})


class AggregateTest(unittest.TestCase):
    def test_groups_counts_and_ordering(self):
        frag = sm.section(PAGES["/company/example-hotels"], "report-list-to")
        groups = sm.aggregate(sm.parse_items(frag), "from_program")
        self.assertEqual([g["program"] for g in groups], ["Alpha Airways Club", "Beta Inns Rewards"])
        alpha, beta = groups
        self.assertEqual((alpha["Match"], alpha["Challenge"], alpha["Deny"]), (1, 1, 0))
        self.assertEqual(alpha["total"], 2)
        self.assertEqual(alpha["success_rate"], 1.0)
        self.assertEqual(alpha["latest"], "2026-11-20")
        self.assertEqual(beta["success_rate"], 0.0)


class ResolveTest(unittest.TestCase):
    def setUp(self):
        self.slugs = sm.load_slugs()

    def test_exact_key_alias_and_name(self):
        self.assertEqual(sm.resolve("world_of_hyatt", self.slugs)[0], "world_of_hyatt")
        self.assertEqual(sm.resolve("Hyatt", self.slugs)[0], "world_of_hyatt")
        self.assertEqual(sm.resolve("Marriott Bonvoy", self.slugs)[0], "marriott_bonvoy")
        self.assertEqual(sm.resolve("KLM", self.slugs)[0], "flying_blue")

    def test_fuzzy_alias(self):
        self.assertEqual(sm.resolve("hilton honors diamond", self.slugs)[0], "hilton_honors")

    def test_unknown(self):
        self.assertEqual(sm.resolve("no such program xyz", self.slugs), (None, None))

    def test_split_tier(self):
        self.assertEqual(sm.split_tier("marriott=Platinum Elite"), ("marriott", "Platinum Elite"))
        self.assertEqual(sm.split_tier(" hyatt "), ("hyatt", ""))


class SlugsFileTest(unittest.TestCase):
    def test_schema(self):
        with open(sm.SLUGS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        meta = data["_meta"]
        self.assertRegex(meta["last_updated"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("content_policy", meta)
        progs = data["programs"]
        self.assertGreater(len(progs), 20)
        slugs = [p["slug"] for p in progs.values()]
        self.assertEqual(len(slugs), len(set(slugs)), "duplicate statusmatcher slugs")
        for key, p in progs.items():
            self.assertEqual(set(p), {"name", "slug", "kind", "aliases"}, key)
            self.assertIn(p["kind"], {"airline", "hotel", "car", "casino"}, key)
            self.assertTrue(all(a == a.lower() for a in p["aliases"]), f"{key}: aliases must be lowercase")

    def test_no_fork_only_programs(self):
        with open(sm.SLUGS_FILE, encoding="utf-8") as f:
            self.assertNotIn("localiza", f.read().lower())


class RunOneTest(unittest.TestCase):
    def test_to_lookup_with_details(self):
        r = sm.run_one("to", "example", "", TEST_SLUGS, _args(details=2), SINCE_12_MONTHS, StubFetcher(PAGES))
        self.assertNotIn("error", r)
        self.assertEqual(r["program_key"], "example_rewards")
        self.assertEqual(r["report_count"], 3)
        self.assertEqual(r["request_links"][0], "https://example.com/rewards")
        self.assertEqual(r["tiers_offered"], ["Silver", "Gold"])
        newest = r["by_counterpart"][0]["reports"][0]
        self.assertEqual((newest["from_tier"], newest["to_tier"]), ("Gold", "Silver"))
        self.assertTrue(r["confidence"].startswith("UNVERIFIED"))

    def test_from_lookup_hides_request_info(self):
        r = sm.run_one("from", "example", "Gold", TEST_SLUGS, _args(), SINCE_12_MONTHS, StubFetcher(PAGES))
        self.assertEqual(r["your_tier"], "Gold")
        self.assertIsNone(r["request_links"])
        self.assertEqual(r["by_counterpart"][0]["program"], "Gamma Air Miles")
        self.assertEqual(r["by_counterpart"][0]["Match"], 2)

    def test_unknown_program_is_an_error(self):
        r = sm.run_one("from", "nope", "", TEST_SLUGS, _args(), None, StubFetcher(PAGES))
        self.assertIn("unknown program", r["error"])

    def test_fetch_failure_is_an_error_not_empty(self):
        r = sm.run_one("to", "example", "", TEST_SLUGS, _args(), None, StubFetcher({}))
        self.assertIn("HTTP 404", r["error"])
        self.assertNotIn("by_counterpart", r)

    def test_details_failure_is_recorded(self):
        pages = {k: v for k, v in PAGES.items() if not k.startswith("/report/")}
        r = sm.run_one("to", "example", "", TEST_SLUGS, _args(details=1), SINCE_12_MONTHS, StubFetcher(pages))
        self.assertIn("details_error", r["by_counterpart"][0]["reports"][0])


class TableOutputTest(unittest.TestCase):
    def test_table_escapes_pipes(self):
        r = sm.run_one("to", "example", "", TEST_SLUGS, _args(), SINCE_12_MONTHS, StubFetcher(PAGES))
        buf = io.StringIO()
        sm.print_table([r, {"query": "nope", "error": "boom"}], out=buf)
        out = buf.getvalue()
        self.assertIn("### Matches into Example Rewards", out)
        self.assertIn("| Alpha Airways Club | 1 | 1 | 0 | 2026-11-20 |", out)
        self.assertIn("no / not now", out)
        self.assertIn("**nope**: ERROR boom", out)


class MainTest(unittest.TestCase):
    def test_list_needs_no_network(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = sm.main(["--list"], fetcher=StubFetcher({}))
        self.assertEqual(rc, 0)
        self.assertIn("world_of_hyatt", buf.getvalue())

    def test_requires_a_query(self):
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), \
                unittest.mock.patch("sys.stderr", io.StringIO()):
            sm.main([], fetcher=StubFetcher({}))

    def test_exit_code_when_everything_fails(self):
        with redirect_stdout(io.StringIO()) as buf:
            rc = sm.main(["--from", "hyatt=Globalist", "--to", "marriott"], fetcher=StubFetcher({}), today=TODAY)
        self.assertEqual(rc, 1)
        payload = json.loads(buf.getvalue())
        self.assertEqual(len(payload["results"]), 2)
        self.assertTrue(all("error" in r for r in payload["results"]))
        self.assertEqual(payload["results"][0]["query"], "hyatt")


if __name__ == "__main__":
    unittest.main()
