"""Local data quality checks. No portal requests."""

from datetime import UTC, datetime
from math import isclose
from statistics import quantiles


def measure(db, data, now, sampled, options=None):
    """Learn from successful normal polls, ignoring import and failure periods."""
    options = options or {}
    db.execute(
        "CREATE TABLE IF NOT EXISTS lag(ts INTEGER PRIMARY KEY, minutes INTEGER)"
    )
    if sampled and "delay" in data:
        db.execute(
            "INSERT OR IGNORE INTO lag VALUES (?,?)",
            (int(now.timestamp()), data["delay"]),
        )
        db.execute("DELETE FROM lag WHERE ts<?", (int(now.timestamp()) - 28 * 86400,))
        db.commit()
    values = list(db.execute("SELECT ts,minutes FROM lag ORDER BY ts"))
    data["samples"] = len(values)
    data["stale"] = None
    data.pop("threshold_minutes", None)
    mode = options.get("stale_mode", "automatic")
    if mode == "custom":
        data["threshold_minutes"] = options.get("stale_hours", 24) * 60
        if "delay" in data:
            data["stale"] = data["delay"] > data["threshold_minutes"]
    elif (
        mode == "automatic"
        and "delay" in data
        and values
        and values[-1][0] - values[0][0] >= 14 * 86400
    ):
        # Freeze the baseline during an outage so a stall cannot mask itself.
        baseline = [v for ts, v in values if ts <= values[0][0] + 14 * 86400]
        if (
            len({ts // 86400 for ts, _ in values if ts <= values[0][0] + 14 * 86400})
            >= 10
        ):
            limit = max(
                180,
                round(quantiles(baseline, n=100, method="inclusive")[98] * 1.5) + 60,
            )
            data["threshold_minutes"] = limit
            data["stale"] = data["delay"] > limit
    coverage(db, data, now, options)


def coverage(db, data, now, options):
    """Measure coverage only between observed readings."""
    first, last, count, estimated = db.execute(
        "SELECT min(ts),max(ts),count(*),sum(estimated) FROM readings"
    ).fetchone()
    if count:
        data["missing"] = (last - first) // 900 + 1 - count
        data["estimated"] = estimated
        data["persistent_gaps"] = (
            sum(1 for _ in gap_dates(db, now, options.get("gap_hours", 48)))
            if data["missing"]
            else 0
        )
        data["completeness"] = round(100 * count / (count + data["missing"]), 3)
        data["intervals"] = count
        data["oldest"] = datetime.fromtimestamp(first, UTC)


def differences(hours, records, prefix):
    """Compare actual states and cumulative sums using the same UTC start."""
    bad = set()
    for i, key in enumerate(("energy", "cost"), 1):
        actual = {r["start"]: r for r in records.get(prefix + "_" + key, [])}
        for h in hours:
            if h[i] is None:
                continue
            row = actual.get(h[0].timestamp(), {})
            for field, expected in (("state", h[i]), ("sum", h[i + 2])):
                if row.get(field) is None or not isclose(
                    row[field], expected, abs_tol=1e-6, rel_tol=0
                ):
                    bad.add(h[0])
    return [row for row in hours if row[0] in bad]


def gap_dates(db, now, hours):
    """Yield Pacific dates of persistent interior gaps outside ambiguous wall times."""
    from .intervals import PACIFIC

    query = """SELECT ts,following FROM
        (SELECT ts,lead(ts) OVER (ORDER BY ts) following FROM readings)
        WHERE following-ts>900"""
    cutoff = int(now.timestamp()) - hours * 3600
    for start, end in db.execute(query):
        for stamp in range(start + 900, min(end, cutoff), 900):
            dt = datetime.fromtimestamp(stamp, PACIFIC)
            if dt.replace(fold=0).utcoffset() == dt.replace(fold=1).utcoffset():
                yield dt.date()
