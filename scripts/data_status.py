#!/usr/bin/env python3
"""Offline status checks for the data/*.json reference files.

No network. Two jobs:

1. Transfer bonuses: treat any bonus whose `end_date_inclusive` is before
   today as expired, wherever it sits in the file. `bonuses` prints only the
   bonuses that are still running; `bonuses --sweep` moves past-dated entries
   from `active_bonuses` to `expired_recently` in the file. A sweep is not a
   refresh, so `_meta.last_updated` is left alone.

2. Data age: `age FILE...` prints each file's as-of date and, when the file is
   older than its own `_meta.staleness_days`, a "MAY BE OUT OF DATE" warning.
   Skills quote this line next to any value they take from the file.

Usage:
    python3 scripts/data_status.py bonuses
    python3 scripts/data_status.py bonuses --sweep
    python3 scripts/data_status.py age data/points-valuations.json
"""

import argparse
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Optional

REPO = Path(__file__).resolve().parent.parent
BONUS_FILE = REPO / "data" / "transfer-bonuses.json"
DEFAULT_TTL_DAYS = 90
SWEEP_NOTE = "Expired (moved from active list by its end date; not a fresh scrape)."


def parse_iso_date(value: object) -> Optional[date]:
    """Return a date for a YYYY-MM-DD string, or None if it is not one."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def is_expired(bonus: dict, today: date) -> bool:
    """True when the bonus has a valid end date that is before today."""
    end = parse_iso_date(bonus.get("end_date_inclusive"))
    return end is not None and end < today


def current_bonuses(data: dict, today: date) -> list:
    """Entries of `active_bonuses` that have not passed their end date."""
    return [b for b in data.get("active_bonuses", []) if not is_expired(b, today)]


def _expired_stub(bonus: dict) -> dict:
    return {
        "id": bonus.get("id"),
        "from_display": bonus.get("from_display"),
        "to_display": bonus.get("to_display"),
        "bonus_pct": bonus.get("bonus_pct"),
        "end_date_inclusive": bonus.get("end_date_inclusive"),
        "note": SWEEP_NOTE,
    }


def sweep_expired(data: dict, today: date) -> dict:
    """Return a copy of `data` with past-dated active bonuses moved to expired_recently."""
    active = data.get("active_bonuses", [])
    expired = [b for b in active if is_expired(b, today)]
    if not expired:
        return data
    known_ids = {e.get("id") for e in data.get("expired_recently", [])}
    moved = [_expired_stub(b) for b in expired if b.get("id") not in known_ids]
    return {
        **data,
        "active_bonuses": current_bonuses(data, today),
        "expired_recently": [*data.get("expired_recently", []), *moved],
    }


def age_report(meta: dict, today: date, default_ttl: int = DEFAULT_TTL_DAYS) -> dict:
    """Describe how old a data file is against its declared TTL."""
    ttl = meta.get("staleness_days")
    ttl_days = ttl if isinstance(ttl, int) and ttl > 0 else default_ttl
    last = parse_iso_date(meta.get("last_updated"))
    if last is None:
        return {"last_updated": None, "age_days": None, "ttl_days": ttl_days, "stale": True}
    age_days = (today - last).days
    return {
        "last_updated": last.isoformat(),
        "age_days": age_days,
        "ttl_days": ttl_days,
        "stale": age_days > ttl_days,
    }


def format_age_line(name: str, report: dict) -> str:
    """One line for the user: as-of date, age, and a warning when stale."""
    if report["last_updated"] is None:
        return (f"{name}: no as-of date recorded. MAY BE OUT OF DATE: "
                "confirm values with a current source before relying on them.")
    line = (f"{name}: values as of {report['last_updated']} "
            f"({report['age_days']} days old; limit {report['ttl_days']} days).")
    if report["stale"]:
        line += (" MAY BE OUT OF DATE: programs devalue often; confirm with a "
                 "current source before relying on these numbers.")
    return line


def _load_json(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)


def _write_json(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def _cmd_bonuses(args: argparse.Namespace, today: date) -> int:
    path = Path(args.file)
    data = _load_json(path)
    meta = data.get("_meta", {})
    past = [b.get("id") for b in data.get("active_bonuses", []) if is_expired(b, today)]
    if args.sweep:
        if past:
            _write_json(path, sweep_expired(data, today))
        print(json.dumps({"swept_ids": past, "file": str(path)}, indent=2))
        return 0
    report = age_report(meta, today)
    payload = {
        "today": today.isoformat(),
        "data_age": {**report, "message": format_age_line(path.name, report)},
        "active_bonuses": current_bonuses(data, today),
        "past_end_date_ids": past,
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def _cmd_age(args: argparse.Namespace, today: date) -> int:
    for name in args.files:
        path = Path(name)
        try:
            meta = _load_json(path).get("_meta", {})
        except (OSError, json.JSONDecodeError) as e:
            print(f"{path.name}: could not read ({e}). Treat its values as unverified.")
            continue
        print(format_age_line(path.name, age_report(meta, today)))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    bonuses = sub.add_parser("bonuses", help="list bonuses still running (or --sweep the file)")
    bonuses.add_argument("--file", default=str(BONUS_FILE))
    bonuses.add_argument("--sweep", action="store_true",
                         help="move past-dated active bonuses to expired_recently")
    bonuses.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    age = sub.add_parser("age", help="print as-of date and staleness for data files")
    age.add_argument("files", nargs="+")
    age.add_argument("--today", help="override today's date (YYYY-MM-DD)")
    return parser


def main(argv: Optional[list] = None) -> int:
    args = _build_parser().parse_args(argv)
    today = date.today()
    if args.today:
        today = parse_iso_date(args.today)
        if today is None:
            print(f"ERROR: --today must be YYYY-MM-DD, got {args.today!r}", file=sys.stderr)
            return 2
    if args.command == "bonuses":
        return _cmd_bonuses(args, today)
    return _cmd_age(args, today)


if __name__ == "__main__":
    sys.exit(main())
