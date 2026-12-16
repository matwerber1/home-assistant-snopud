"""Validate local quarter-hours and aggregate integer Wh and cents in UTC."""

import csv
import re
from datetime import UTC, datetime
from decimal import Decimal
from io import StringIO
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
HEADER = [
    "Start",
    "Account Number",
    "Name",
    "Meter",
    "Location",
    "Address",
    "Estimated Indicator",
    "kWh",
    "$",
]


def scaled(value, factor):
    """Convert signed readings to whole Wh or cents without rounding."""
    raw = value.strip()
    accounting = raw.startswith("(") and raw.endswith(")")
    if accounting:
        raw = raw[1:-1].strip()
    # Accept both -$1.23 and $-1.23, but never two signs or two symbols.
    if factor == 100:
        if raw.startswith(("-$", "+$")):
            raw = raw[0] + raw[2:]
        else:
            raw = raw.removeprefix("$")
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", raw):
        raise ValueError("Invalid interval amount")
    if accounting and raw.startswith(("+", "-")):
        raise ValueError("Ambiguous interval sign")
    numerator, denominator = Decimal(raw).as_integer_ratio()
    result, remainder = divmod(numerator * factor, denominator)
    if remainder or result > 2**63 - 1:
        raise ValueError("Invalid interval precision or range")
    return -result if accounting else result


def parse(body, account, meter, start, end, options=None):
    """Validate a whole response before writing any intervals."""
    options = options or {}
    rows = csv.reader(StringIO(body))
    header = next(rows, None)
    if header not in (HEADER, HEADER[:-1]):
        raise ValueError("Unexpected CSV")
    points = {}
    for row in rows:
        if len(row) != len(header):
            raise ValueError("Unexpected CSV row")
        stamp, acct, _, label, _, _, flag, usage, cost = (
            row if header == HEADER else [*row, ""]
        )
        # Rate descriptions can change within the requested history.
        meter_id = label.partition(" - ")[0].strip()
        if acct != account or meter_id != f"Meter #{meter}":
            raise ValueError("Unexpected meter")
        sample = interval(stamp, flag, usage, cost, start, end, options)
        if sample is None:
            continue
        key, point = sample
        if points.setdefault(key, point) != point:
            raise ValueError("Conflicting duplicate")
    return points


def interval(stamp, flag, usage, cost, start, end, options):
    """Apply identical timestamp, unit and estimate rules to each stream."""
    local = datetime.strptime(stamp, "%m/%d/%Y %I:%M:%S %p")
    if local.minute % 15 or local.second or not start <= local.date() <= end:
        raise ValueError("Invalid timestamp")
    choices = {int(local.replace(tzinfo=PACIFIC, fold=f).timestamp()) for f in (0, 1)}
    # Ambiguous fall-back wall times cannot identify either UTC interval.
    if len(choices) != 1 or not usage.strip():
        return None
    estimated = bool(
        flag.strip() and flag.strip().lower() not in ("false", "no", "0", "n")
    )
    if estimated and not options.get("include_estimates", True):
        return None
    cents = None
    if options.get("import_cost", True):
        if cost.strip():
            cents = scaled(cost, 100)
        elif options.get("missing_cost") == "skip":
            return None
    key = choices.pop()
    point = (
        scaled(usage, 1000),
        cents,
        estimated,
    )
    return key, point


def hourly(rows):
    """Yield complete UTC hours and running totals without filling gaps."""
    from itertools import groupby

    energy = cost = 0
    for hour, group in groupby(rows, lambda row: row[0] // 3600):
        values = list(group)
        if len(values) != 4:
            continue
        wh = sum(v[1] for v in values)
        cents = (
            sum(v[2] for v in values) if all(v[2] is not None for v in values) else None
        )
        energy += wh
        cost += cents or 0
        yield (
            datetime.fromtimestamp(hour * 3600, UTC),
            wh / 1000,
            cents / 100 if cents is not None else None,
            energy / 1000,
            cost / 100 if cents is not None else None,
        )
