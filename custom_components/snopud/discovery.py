"""Discover account membership from the electric CSV, excluding names and addresses."""

import csv
import re
from hashlib import sha256
from io import StringIO

from .intervals import HEADER, interval

CHANNEL = re.compile(
    r"\b(?:solar|generation|generated|production|export(?:ed)?|inverter|reverse|received|credit|net metering)\b",
    re.IGNORECASE,
)


def records(body, listed):
    """Require known CSV columns and exact meter IDs from the active form."""
    rows = csv.reader(StringIO(body))
    header = next(rows, None)
    if header not in (HEADER, HEADER[:-1]):
        raise ValueError("Unexpected CSV header")
    for row in rows:
        if len(row) != len(header):
            raise ValueError("Unexpected CSV row")
        stamp, account, _, label, _, _, flag, usage, *price = row
        number, _, rate = label.partition(" - ")
        meter = number.strip().removeprefix("Meter #")
        if (
            not number.startswith("Meter #")
            or meter not in listed
            or not re.fullmatch("[0-9]+", account)
        ):
            raise ValueError("Unrecognized account or meter")
        yield account, meter, rate, (stamp, flag, usage, price[0] if price else "")


def accounts(body, listed):
    """Map accounts to IDs actually seen, without assuming all listed meters belong together."""
    result = {}
    for account, meter, _, _ in records(body, listed):
        result.setdefault(account, set()).add(meter)
    return result


def source_key(meter):
    return sha256(meter.encode()).hexdigest()


def role(meter, rate):
    """The numeric Consumption channel is the default. Hold other channels apart."""
    if CHANNEL.search(rate) or not meter.isdigit():
        return "unclassified"
    return "consumption"


def streams(body, listed, account, start, end, options):
    """Validate the entire export before writing selected-account rows."""
    points = {}
    matched = False
    for acct, meter, rate, fields in records(body, listed):
        if acct != account:
            continue
        matched = True
        sample = interval(*fields, start, end, options)
        if sample is None:
            continue
        stamp, values = sample
        key = (meter, stamp)
        reading = (*values, role(meter, rate))
        if points.setdefault(key, reading) != reading:
            raise ValueError("Conflicting readings for one meter")
    return matched, points
