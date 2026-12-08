#!/usr/bin/env python3
"""best-card.py: rank the cards in a wallet by the value they return on a purchase.

Value is points per dollar times cents per point, not the raw multiplier. A 4x
card in a 0.6 cent currency loses to a 2x card in a 1.7 cent currency.

Data (read-only):
  data/my-cards.local.json        your wallet (gitignored). Start from
                                  data/my-cards.example.json.
  data/points-valuations.json     cents-per-point floor and ceiling
  data/merchant-categories.json   categories, parent fallback, merchant names
  data/earn-stack.local.json      shopping portals and promo sources (optional,
                                  falls back to data/earn-stack.example.json)

Usage:
  python3 scripts/best-card.py dining
  python3 scripts/best-card.py groceries --amount 250 --spent-ytd 24800
  python3 scripts/best-card.py --merchant "Whole Foods" --amount 180
  python3 scripts/best-card.py hotels --via-portal chase_travel
  python3 scripts/best-card.py online_retail --amount 300 --portal-pct 8 --portal-currency amex_membership_rewards
  python3 scripts/best-card.py --table
  python3 scripts/best-card.py --list-categories
  python3 scripts/best-card.py dining --json
  python3 scripts/best-card.py dining --cards path/to/wallet.json

Exit codes: 0 ok, 2 bad input or missing data file.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from typing import Optional

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
WALLET_PATH = os.path.join(DATA, "my-cards.local.json")
WALLET_EXAMPLE = os.path.join(DATA, "my-cards.example.json")
VALUATIONS_PATH = os.path.join(DATA, "points-valuations.json")
MERCHANTS_PATH = os.path.join(DATA, "merchant-categories.json")
STACK_PATH = os.path.join(DATA, "earn-stack.local.json")
STACK_EXAMPLE = os.path.join(DATA, "earn-stack.example.json")

VALUATION_SECTIONS = ("credit_card_points", "airline_miles", "hotel_points")
CAP_PERIODS = ("calendar_year", "cardmember_year", "quarter", "month")
DEFAULT_REVERIFY_DAYS = 30


class DataError(Exception):
    """A data file is missing or malformed. The message says how to fix it."""


def die(msg: str, code: int = 2) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def _rel(path: str) -> str:
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


def load_json(path: str) -> dict:
    if not os.path.exists(path):
        raise DataError(f"missing data file: {_rel(path)}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        raise DataError(f"{_rel(path)} is not valid JSON: {exc}") from exc


def load_wallet(path: Optional[str]) -> dict:
    """Load the wallet. A missing default wallet gets a copy-the-example hint."""
    target = path or WALLET_PATH
    if not os.path.exists(target):
        if path:
            raise DataError(f"wallet file not found: {path}")
        raise DataError(
            f"no wallet at {_rel(WALLET_PATH)}. Create it from the example:\n"
            f"  cp {_rel(WALLET_EXAMPLE)} {_rel(WALLET_PATH)}\n"
            "then replace the example cards with yours (it's gitignored). "
            "Or pass any wallet file with --cards PATH."
        )
    wallet = load_json(target)
    if not isinstance(wallet.get("cards"), list) or not wallet["cards"]:
        raise DataError(f"{_rel(target)} has no 'cards' list.")
    return wallet


# --- categories and merchants ---------------------------------------------

class Taxonomy:
    """Categories, their parent chain and the merchant name matcher."""

    def __init__(self, data: dict):
        cats = data.get("categories")
        if not isinstance(cats, dict) or "other" not in cats:
            raise DataError("merchant-categories.json needs a 'categories' map with 'other'.")
        self.parents = {name: (spec or {}).get("parent") for name, spec in cats.items()}
        for name in self.parents:
            self.chain(name)  # raises on unknown parent or a cycle
        self.matchers = self._build_matchers(data.get("merchants", []))

    @property
    def categories(self) -> list[str]:
        return list(self.parents)

    def chain(self, category: str) -> list[str]:
        """category, its parent, its grandparent ... ending at 'other'."""
        out: list[str] = []
        node: Optional[str] = category
        while node is not None:
            if node not in self.parents:
                raise DataError(f"unknown category '{node}' in merchant-categories.json")
            if node in out:
                raise DataError(f"category parent cycle at '{node}'")
            out.append(node)
            node = self.parents[node]
        if out[-1] != "other":
            raise DataError(f"category '{category}' does not end at 'other'")
        return out

    def _build_matchers(self, groups: list) -> list[tuple]:
        seen: dict[str, str] = {}
        entries = []
        for group in groups:
            category = group.get("category")
            if category not in self.parents:
                raise DataError(f"merchant group uses unknown category '{category}'")
            for raw in group.get("names", []):
                name = raw.strip().lower()
                if not name:
                    continue
                if name in seen:
                    raise DataError(
                        f"merchant name '{name}' listed twice ({seen[name]} and {category})")
                seen[name] = category
                entries.append((name, category, group.get("note")))
        # Longest (most specific) name first. Stable sort keeps file order on ties.
        entries.sort(key=lambda e: len(e[0]), reverse=True)
        return [(name, category, note, _word_regex(name)) for name, category, note in entries]

    def classify(self, merchant: str) -> Optional[dict]:
        text = merchant.lower()
        for name, category, note, rx in self.matchers:
            if rx.search(text):
                return {"category": category, "matched": name, "note": note}
        return None


def _word_regex(name: str) -> "re.Pattern[str]":
    """Match name as whole words. Any run of spaces in name matches any whitespace."""
    body = r"\s+".join(re.escape(part) for part in name.split())
    return re.compile(rf"(?<![a-z0-9]){body}(?![a-z0-9])", re.IGNORECASE)


# --- valuations -------------------------------------------------------------

def build_cpp_lookup(valuations: dict) -> dict:
    """Flatten valuation sections into {program_key: {floor, ceiling, name}}."""
    lookup = {"cash": {"floor": 1.0, "ceiling": 1.0, "name": "Cash back"}}
    for section in VALUATION_SECTIONS:
        for key, entry in valuations.get(section, {}).items():
            if isinstance(entry, dict):
                lookup[key] = {
                    "floor": entry.get("floor"),
                    "ceiling": entry.get("ceiling"),
                    "name": entry.get("name", key),
                }
    return lookup


# --- earn math --------------------------------------------------------------

def resolve_rate(rates: dict, category: str, tax: Taxonomy) -> tuple[Optional[float], Optional[str]]:
    """First rate on the category's parent chain, and which key supplied it."""
    for key in tax.chain(category):
        if key in rates:
            return rates[key], key
    return None, None


def swipe_rate(card: dict, category: str, tax: Taxonomy) -> tuple[float, str]:
    earn = card.get("earn", {})
    rate, key = resolve_rate(earn, category, tax)
    if rate is None:
        return 1.0, "other"
    return rate, key


def portal_rate(card: dict, portal: str, category: str, tax: Taxonomy) -> tuple[Optional[float], Optional[str]]:
    """Rate when booked through an issuer travel portal, or (None, None)."""
    spec = card.get("portal_earn", {}).get(portal)
    if spec is None:
        return None, None
    if isinstance(spec, (int, float)):
        # A flat portal rate covers travel and everything under it.
        return (spec, "travel") if "travel" in tax.chain(category) else (None, None)
    return resolve_rate(spec, category, tax)


def apply_cap(card: dict, key: str, rate: float, base: float,
              amount: Optional[float], spent: Optional[float]) -> dict:
    """Effective multiplier after a category cap.

    Without --spent-ytd the cap is shown as a note only. With it, spend past the
    cap earns after_rate (default: the card's base rate), and a purchase that
    crosses the cap is split.
    """
    cap = card.get("caps", {}).get(key)
    out = {"multiplier": rate, "cap": None, "cap_note": None, "split": None}
    if cap is None or key == "other":
        return out
    if isinstance(cap, str):
        out["cap_note"] = cap
        out["cap"] = {"note": cap, "enforced": False}
        return out
    limit = cap.get("amount")
    after = cap.get("after_rate", base)
    period = cap.get("period", "calendar_year")
    out["cap"] = {"amount": limit, "period": period, "after_rate": after,
                  "note": cap.get("note"), "enforced": spent is not None}
    if limit is None:
        out["cap_note"] = cap.get("note")
        return out
    period_lbl = period.replace("_", " ")
    if spent is None:
        out["cap_note"] = (f"{rate:g}x up to ${limit:,.0f} per {period_lbl}, then {after:g}x. "
                           "Pass --spent-ytd to apply it.")
        return out
    remaining = max(limit - spent, 0.0)
    if remaining <= 0:
        out["multiplier"] = after
        out["cap_note"] = f"Cap of ${limit:,.0f} per {period_lbl} reached. Earning {after:g}x."
        return out
    if amount and amount > remaining:
        bonus_dollars = remaining
        base_dollars = amount - remaining
        points = bonus_dollars * rate + base_dollars * after
        out["multiplier"] = points / amount
        out["split"] = {"bonus_dollars": bonus_dollars, "bonus_rate": rate,
                        "after_dollars": base_dollars, "after_rate": after}
        out["cap_note"] = (f"Crosses the cap: ${bonus_dollars:,.2f} at {rate:g}x, "
                           f"${base_dollars:,.2f} at {after:g}x.")
        return out
    out["cap_note"] = f"${remaining:,.0f} left under the ${limit:,.0f} {period_lbl} cap."
    return out


def card_handle(card: dict) -> str:
    return str(card.get("id") or card.get("name", "?"))


def spent_for(card: dict, spent: dict) -> Optional[float]:
    """Spend so far for this card. Per-card entries beat the wallet-wide '*' value."""
    for key in (card.get("id"), card.get("name")):
        if key and key.lower() in spent:
            return spent[key.lower()]
    return spent.get("*")


def rank_cards(category: str, wallet: dict, cpp: dict, mode: str, tax: Taxonomy,
               amount: Optional[float] = None, spent: Optional[dict] = None,
               via_portal: Optional[str] = None) -> list[dict]:
    spent = spent or {}
    rows = []
    for card in wallet.get("cards", []):
        base = card.get("earn", {}).get("other", 1)
        rate, key = swipe_rate(card, category, tax)
        channel = "swipe"
        if via_portal:
            p_rate, p_key = portal_rate(card, via_portal, category, tax)
            if p_rate is not None and p_rate > rate:
                rate, key, channel = p_rate, p_key, via_portal
        capped = apply_cap(card, key, rate, base, amount, spent_for(card, spent)) \
            if channel == "swipe" else {"multiplier": rate, "cap": None, "cap_note": None, "split": None}
        program = card.get("points_program")
        val = cpp.get(program, {})
        cents = val.get(mode)
        mult = capped["multiplier"]
        rows.append({
            "id": card.get("id"),
            "card": card.get("name", "?"),
            "program_key": program,
            "program": val.get("name", program),
            "channel": channel,
            "rate_key": key,
            "is_bonus": key != "other",
            "fallback": key != category,
            "listed_multiplier": rate,
            "multiplier": round(mult, 4),
            "cpp": cents,
            "value_per_dollar": round(mult * cents, 4) if cents is not None else None,
            "cap": capped["cap"],
            "cap_note": capped["cap_note"],
            "split": capped["split"],
            "unverified": not card.get("verified", False),
        })
    rows.sort(key=lambda r: (r["value_per_dollar"] if r["value_per_dollar"] is not None else -1,
                             r["multiplier"]), reverse=True)
    return rows


def portal_only_rates(category: str, wallet: dict, cpp: dict, mode: str,
                      tax: Taxonomy) -> list[dict]:
    """Issuer travel portal rates that beat the card's swipe rate for this category."""
    out = []
    for card in wallet.get("cards", []):
        swipe, _ = swipe_rate(card, category, tax)
        cents = cpp.get(card.get("points_program"), {}).get(mode)
        for portal in card.get("portal_earn", {}):
            rate, _ = portal_rate(card, portal, category, tax)
            if rate is not None and rate > swipe:
                out.append({"card": card.get("name", "?"), "portal": portal, "multiplier": rate,
                            "value_per_dollar": round(rate * cents, 4) if cents is not None else None})
    return out


# --- freshness --------------------------------------------------------------

def staleness_days(last_verified: Optional[str], today: datetime.date) -> Optional[int]:
    if not last_verified:
        return None
    try:
        return (today - datetime.date.fromisoformat(last_verified)).days
    except (TypeError, ValueError):
        return None


def freshness_flags(wallet: dict, tax: Taxonomy, cpp: dict,
                    today: Optional[datetime.date] = None) -> list[str]:
    """Warnings about cards whose rates need a live re-check, plus schema problems."""
    today = today or datetime.date.today()
    threshold = wallet.get("_meta", {}).get("reverify_after_days", DEFAULT_REVERIFY_DAYS)
    out = []
    for card in wallet.get("cards", []):
        name = card.get("name", "?")
        age = staleness_days(card.get("last_verified"), today)
        if not card.get("verified", False):
            out.append(f"{name}: rates NOT verified "
                       f"({card.get('verified_source') or 'source unknown'}).")
        elif age is None:
            out.append(f"{name}: marked verified but has no valid last_verified date.")
        elif age > threshold:
            out.append(f"{name}: last verified {age} days ago (more than {threshold}). "
                       "Re-check current rates.")
        unknown = sorted(k for k in card.get("earn", {}) if k not in tax.parents)
        if unknown:
            out.append(f"{name}: unknown earn categories ignored: {', '.join(unknown)}.")
        if "other" not in card.get("earn", {}):
            out.append(f"{name}: no 'other' base rate. Assuming 1x.")
        if card.get("points_program") not in cpp:
            out.append(f"{name}: points_program '{card.get('points_program')}' has no "
                       "valuation. Its value shows as '?'.")
        for key, cap in card.get("caps", {}).items():
            if isinstance(cap, dict) and cap.get("period", "calendar_year") not in CAP_PERIODS:
                out.append(f"{name}: cap on '{key}' has unknown period '{cap.get('period')}'.")
    return out


# --- output -----------------------------------------------------------------

def fmt_cents(x) -> str:
    return f"{x:.2f}¢" if isinstance(x, (int, float)) else "?"


def earn_label(r: dict) -> str:
    lbl = f"{r['multiplier']:g}x"
    if r["split"]:
        lbl += " (blended, crosses cap)"
    elif r["channel"] != "swipe":
        lbl += f" via {r['channel']}"
    elif not r["is_bonus"]:
        lbl += " (base)"
    elif r["fallback"]:
        lbl += f" (as {r['rate_key']})"
    return lbl


def print_ranking(category: str, rows: list[dict], amount: Optional[float], mode: str) -> None:
    print(f"\nBest card for **{category}** spend (value first, {mode} cpp):\n")
    header = ["#", "Card", "Earn", "Currency", "cpp", "Value back / $"]
    if amount:
        header += [f"Pts on ${amount:g}", f"Value on ${amount:g}"]
    print("| " + " | ".join(header) + " |")
    print("|" + "|".join(["---"] * len(header)) + "|")
    for i, r in enumerate(rows, 1):
        cols = [str(i), r["card"] + (" ⚠" if r["unverified"] else ""), earn_label(r),
                str(r["program"]), fmt_cents(r["cpp"]), fmt_cents(r["value_per_dollar"])]
        if amount:
            pts = r["multiplier"] * amount
            val = (f"${r['value_per_dollar'] / 100 * amount:,.2f}"
                   if r["value_per_dollar"] is not None else "?")
            cols += [f"{pts:,.0f}", val]
        print("| " + " | ".join(cols) + " |")

    winner = next((r for r in rows if r["value_per_dollar"] is not None), None)
    if winner:
        line = (f"\n→ Use **{winner['card']}**: {earn_label(winner)} {winner['program']} "
                f"= {fmt_cents(winner['value_per_dollar'])} back per dollar")
        if amount:
            line += f" (${winner['value_per_dollar'] / 100 * amount:,.2f} on ${amount:g})"
        print(line + ".")
    notes = [r for r in rows if r["cap_note"]]
    for r in notes:
        print(f"  Cap, {r['card']}: {r['cap_note']}")
    if any(r["unverified"] for r in rows):
        print("\n⚠ = rates not verified against the issuer. Check live before relying on them.")


def print_portal_only(items: list[dict]) -> None:
    if not items:
        return
    print("\nIssuer travel portal rates (portal bookings only, not a swipe):")
    for p in items:
        print(f"  - {p['card']} via {p['portal']}: {p['multiplier']:g}x = "
              f"{fmt_cents(p['value_per_dollar'])} per dollar. Rerun with --via-portal "
              f"{p['portal']} to rank it. Compare the portal price with booking direct.")


def stack_value(rows: list[dict], portal_pct: float, portal_currency: str,
                cpp: dict, mode: str) -> dict:
    card = next((r for r in rows if r["value_per_dollar"] is not None), None)
    portal_cpp = cpp.get(portal_currency, {}).get(mode)
    if portal_cpp is None:
        raise DataError(f"unknown portal currency '{portal_currency}'. Use 'cash' or a "
                        "key from data/points-valuations.json.")
    portal_vpd = portal_pct * portal_cpp
    card_vpd = card["value_per_dollar"] if card else 0.0
    return {"card": card["card"] if card else None, "card_value_per_dollar": card_vpd,
            "portal_pct": portal_pct, "portal_currency": portal_currency,
            "portal_cpp": portal_cpp, "portal_value_per_dollar": round(portal_vpd, 4),
            "total_value_per_dollar": round(card_vpd + portal_vpd, 4)}


def print_stack(stack: dict, rows: list[dict], portal_name: Optional[str],
                amount: Optional[float]) -> None:
    label = portal_name or f"Shopping portal ({stack['portal_currency']})"
    card = next((r for r in rows if r["value_per_dollar"] is not None), None)
    print("\n--- Stacked with a shopping portal ---")
    print("| Layer | Detail | Value back / $ |")
    print("|---|---|---|")
    if card:
        print(f"| Card swipe | {card['card']} {earn_label(card)} {card['program']} "
              f"| {fmt_cents(stack['card_value_per_dollar'])} |")
    print(f"| {label} | {stack['portal_pct']:g}% in {stack['portal_currency']} at "
          f"{fmt_cents(stack['portal_cpp'])} | {fmt_cents(stack['portal_value_per_dollar'])} |")
    print(f"| **Stacked total** | | **{fmt_cents(stack['total_value_per_dollar'])}** |")
    if amount:
        print(f"\n→ On ${amount:g}: ${stack['total_value_per_dollar'] / 100 * amount:,.2f} back.")
    print("Portal rates change per merchant and per day. Confirm the live rate at "
          "cashbackmonitor.com or evreward.com before buying.")


def print_table(wallet: dict, cpp: dict, mode: str, tax: Taxonomy) -> None:
    print(f"\nValue back per dollar ({mode} cpp). Parent fallback applied, caps not applied.\n")
    cats = tax.categories
    print("| Card | " + " | ".join(cats) + " |")
    print("|" + "|".join(["---"] * (len(cats) + 1)) + "|")
    for card in wallet.get("cards", []):
        c = cpp.get(card.get("points_program"), {}).get(mode)
        cells = [card.get("name", "?") + (" ⚠" if not card.get("verified", False) else "")]
        for cat in cats:
            rate, _ = swipe_rate(card, cat, tax)
            cells.append(fmt_cents(rate * c) if c is not None else "?")
        print("| " + " | ".join(cells) + " |")


def load_stack(path: Optional[str]) -> tuple[dict, str]:
    if path:
        return load_json(path), path
    if os.path.exists(STACK_PATH):
        return load_json(STACK_PATH), STACK_PATH
    return load_json(STACK_EXAMPLE), STACK_EXAMPLE


def print_portals(stack: dict, source: str) -> None:
    print(f"\nShopping portals from {_rel(source)} (stack on top of the card swipe):\n")
    print("| Portal | Pays in | Look up live at | Note |")
    print("|---|---|---|---|")
    for p in stack.get("shopping_portals", []):
        print(f"| {p.get('name', '?')} | {p.get('pays_in', '?')} | {p.get('check_url') or 'n/a'} "
              f"| {p.get('notes', '')} |")
    agg = stack.get("_meta", {}).get("live_lookup_sources", {}).get("portal_aggregators", [])
    if agg:
        print(f"\nCompare every portal for the merchant at: {', '.join(agg)}")


def print_promos(stack: dict, source: str) -> None:
    print(f"\nPromo sources from {_rel(source)}. Check live before travel or online spend:\n")
    print("| Program | Type | Check at | Note |")
    print("|---|---|---|---|")
    for p in stack.get("promo_sources", []):
        print(f"| {p.get('program', '?')} | {p.get('type', '?')} | {p.get('check_url') or 'n/a'} "
              f"| {p.get('notes', '')} |")
    active = stack.get("active_promos", [])
    print(f"\nRegistered active promos: {len(active)}." if active else
          "\nNo active promos registered. Promos are time-boxed and usually need "
          "registration before the stay or purchase.")


# --- CLI --------------------------------------------------------------------

def parse_spent(values: list[str]) -> dict:
    """--spent-ytd 1200 (every capped card) or --spent-ytd ID=1200 (one card)."""
    out: dict[str, float] = {}
    for raw in values or []:
        key, sep, num = raw.rpartition("=")
        key = key.strip().lower() if sep else "*"
        try:
            dollars = float(num.replace(",", "").replace("$", ""))
        except ValueError:
            raise DataError(f"--spent-ytd needs dollars, got '{raw}'")
        if dollars < 0:
            raise DataError(f"--spent-ytd can't be negative, got '{raw}'")
        out[key] = dollars
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Rank wallet cards by value returned on a spend category.")
    p.add_argument("category", nargs="?", help="Spend category (see --list-categories).")
    p.add_argument("--merchant", help="Merchant name, classified to a category.")
    p.add_argument("--amount", type=float, help="Purchase amount in dollars.")
    p.add_argument("--mode", choices=["floor", "ceiling"], default="floor",
                   help="Valuation mode. Default floor (conservative).")
    p.add_argument("--spent-ytd", action="append", metavar="[ID=]DOLLARS",
                   help="Spend already made in this category in the cap's current period "
                        "(year to date for annual caps, quarter to date for quarterly). "
                        "A bare number applies to every capped card. ID=DOLLARS targets one "
                        "card by id or name. Repeatable.")
    p.add_argument("--via-portal", metavar="PORTAL",
                   help="Rank as if booked through this issuer travel portal (portal_earn key).")
    p.add_argument("--portal-pct", type=float,
                   help="Live shopping portal rate (8 for 8%%) to stack on the winning card.")
    p.add_argument("--portal-currency", default="cash",
                   help="What the shopping portal pays: 'cash' or a valuation key. Default cash.")
    p.add_argument("--portal-name", help="Shopping portal name for display.")
    p.add_argument("--table", action="store_true", help="Print the full earn matrix.")
    p.add_argument("--list-categories", action="store_true", help="List categories and parents.")
    p.add_argument("--json", action="store_true", help="Machine-readable output.")
    p.add_argument("--portals", action="store_true", help="List shopping portals.")
    p.add_argument("--promos", action="store_true", help="List promo sources.")
    p.add_argument("--cards", metavar="PATH", help="Wallet file. Default data/my-cards.local.json.")
    p.add_argument("--stack", metavar="PATH",
                   help="Booster registry. Default data/earn-stack.local.json, then the example.")
    p.add_argument("--valuations", metavar="PATH", help=argparse.SUPPRESS)
    p.add_argument("--merchants-file", metavar="PATH", help=argparse.SUPPRESS)
    p.add_argument("--today", metavar="YYYY-MM-DD", help=argparse.SUPPRESS)
    return p


def run(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    tax = Taxonomy(load_json(args.merchants_file or MERCHANTS_PATH))

    if args.list_categories:
        for cat in tax.categories:
            print(f"{cat:18} -> {' -> '.join(tax.chain(cat)[1:]) or '(base rate)'}")
        return 0

    if args.portals or args.promos:
        stack, source = load_stack(args.stack)
        if args.portals:
            print_portals(stack, source)
        if args.promos:
            print_promos(stack, source)
        return 0

    wallet = load_wallet(args.cards)
    cpp = build_cpp_lookup(load_json(args.valuations or VALUATIONS_PATH))
    try:
        today = datetime.date.fromisoformat(args.today) if args.today else None
    except ValueError:
        raise DataError(f"--today needs YYYY-MM-DD, got '{args.today}'")
    flags = freshness_flags(wallet, tax, cpp, today)

    if args.table:
        print_table(wallet, cpp, args.mode, tax)
        if flags:
            print("\nRe-verify before trusting:\n  - " + "\n  - ".join(flags))
        return 0

    category = args.category
    merchant = None
    if args.merchant:
        merchant = tax.classify(args.merchant)
        if not merchant:
            raise DataError(f"could not classify merchant '{args.merchant}'. Pass a category "
                            "(see --list-categories) or add the name to "
                            "data/merchant-categories.json.")
        category = merchant["category"]
    if not category:
        raise DataError("give a category or --merchant. See --list-categories or --help.")
    if category not in tax.parents:
        raise DataError(f"unknown category '{category}'. Valid: {', '.join(tax.categories)}")

    spent = parse_spent(args.spent_ytd)
    rows = rank_cards(category, wallet, cpp, args.mode, tax, args.amount, spent, args.via_portal)
    portal_only = [] if args.via_portal else portal_only_rates(category, wallet, cpp, args.mode, tax)
    stack = (stack_value(rows, args.portal_pct, args.portal_currency, cpp, args.mode)
             if args.portal_pct is not None else None)

    if args.json:
        print(json.dumps({
            "category": category,
            "category_chain": tax.chain(category),
            "merchant": ({"input": args.merchant, **merchant} if merchant else None),
            "mode": args.mode,
            "amount": args.amount,
            "via_portal": args.via_portal,
            "ranking": rows,
            "portal_only": portal_only,
            "shopping_portal_stack": stack,
            "reverify": flags,
        }, indent=2))
        return 0

    if merchant:
        print(f"Merchant '{args.merchant}' → category '{category}' (matched '{merchant['matched']}').")
        if merchant.get("note"):
            print(f"  Note: {merchant['note']}")
    print_ranking(category, rows, args.amount, args.mode)
    print_portal_only(portal_only)
    if stack:
        print_stack(stack, rows, args.portal_name, args.amount)
    if flags:
        print("\nRe-verify current rates before trusting (check these live):")
        for f in flags:
            print(f"  - {f}")
    return 0


def main() -> None:
    try:
        sys.exit(run())
    except DataError as exc:
        die(str(exc))


if __name__ == "__main__":
    main()
