"""Read-only Pacific-time reports over a consistent archive snapshot."""

import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta
from itertools import groupby

from .discovery import source_key
from .intervals import PACIFIC

DAY = timedelta(days=1)


def masked(value):
    """Avoid publishing complete identifiers as state or history."""
    return "••••" + (value[-4:] if len(value) > 4 else "")


def midnight(day):
    return int(datetime.combine(day, time.min, PACIFIC).timestamp())


def catalog(db, portal, reveal):
    """Resolve only sources present in this entry, never unrelated portal meters."""
    known = set(getattr(portal, "listed", ()))
    if meter := portal.credentials.get("meter"):
        known.add(meter)
    names = {source_key(m): m for m in known} if reveal else {}
    records = db.execute("""
        SELECT source,suffix,min(ts),max(ts),group_concat(DISTINCT role)
        FROM meter_samples JOIN sources USING(source)
        GROUP BY source ORDER BY max(ts) DESC, source
    """)
    return [
        {
            "id": key[:16],
            "label": names.get(key, "••••" + suffix),
            "first": datetime.fromtimestamp(first, PACIFIC).isoformat(),
            "last": datetime.fromtimestamp(last, PACIFIC).isoformat(),
            "role": role,
        }
        for key, suffix, first, last, role in records
    ]


def samples(db, start, end, source, cost):
    """Include empty slots, accounting for 23- and 25-hour Pacific days."""
    lo, hi = midnight(start), midnight(end + DAY)
    if source:
        cursor = db.execute(
            """SELECT ts,wh,cents,estimated FROM meter_samples
            WHERE substr(source,1,16)=? AND ts>=? AND ts<?""",
            (source, lo, hi),
        )
    else:
        cursor = db.execute(
            "SELECT ts,wh,cents,estimated FROM readings WHERE ts>=? AND ts<?", (lo, hi)
        )
    points = {ts: (wh, cents if cost else None, est) for ts, wh, cents, est in cursor}
    return [
        (datetime.fromtimestamp(ts, PACIFIC), *points.get(ts, (None, None, 0)))
        for ts in range(lo, hi, 900)
    ]


def summary(points):
    """Return signed sums in integer units and counts for quality flags."""
    rows = [(w, c, e) for _, w, c, e in points if w is not None]
    prices = [c for _, c, _ in rows if c is not None]
    return {
        "wh": sum(w for w, _, _ in rows) if rows else None,
        "cents": sum(prices) if rows and len(prices) == len(rows) else None,
        "count": len(rows),
        "missing": len(points) - len(rows),
        "estimated": sum(e for _, _, e in rows),
        "negative": sum(w < 0 or (c is not None and c < 0) for w, c, _ in rows),
    }


def bucket(dt, unit):
    if unit == "month":
        return dt.strftime("%Y-%m")
    if unit == "day":
        return dt.date().isoformat()
    return (dt.replace(minute=0) if unit == "hour" else dt).isoformat(
        timespec="minutes"
    )


def period(db, start, end, source, cost, unit):
    points = samples(db, start, end, source, cost)
    groups = groupby(points, lambda p: bucket(p[0], unit))
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "total": summary(points),
        "rows": [{"time": label, **summary(list(items))} for label, items in groups],
    }


def report(history, msg):
    """Read one entry and optionally the immediately preceding equal-day range."""
    start, end = (date.fromisoformat(msg[k]) for k in ("start", "end"))
    if not 0 <= (end - start).days < 366 or start.year < 1971 or end.year > 9998:
        raise ValueError
    source = msg.get("source", "")
    reveal = msg.get("reveal", False)
    portal = history.portal
    account = portal.credentials["account"]
    with closing(
        sqlite3.connect(history.path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        meters = catalog(db, portal, reveal) if history.account_mode else []
        if source and source not in {m["id"] for m in meters}:
            raise ValueError
        if not history.account_mode:
            meter = portal.credentials["meter"]
            meters = [
                {
                    "id": "",
                    "label": meter if reveal else masked(meter),
                    "role": "legacy",
                }
            ]
        args = (source, history.cost, msg["unit"])
        result = {
            "account": account if reveal else masked(account),
            "meters": meters,
            "current": period(db, start, end, *args),
        }
        if msg.get("compare"):
            result["previous"] = period(
                db, start - (end - start) - DAY, start - DAY, *args
            )
        return result
