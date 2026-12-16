"""Preserve per-meter provenance and materialize one signed account series."""

from collections import defaultdict
from datetime import UTC, datetime
from itertools import groupby

from .discovery import source_key, streams

SCHEMA = """CREATE TABLE IF NOT EXISTS meter_samples(
 source TEXT,ts INTEGER,wh INTEGER,cents INTEGER,estimated INTEGER,role TEXT,
 PRIMARY KEY(source,ts))"""


def prepare(db, credentials):
    """Seed the legacy meter once, retaining the existing aggregate and checkpoint."""
    db.execute(SCHEMA)
    db.execute("CREATE INDEX IF NOT EXISTS by_time ON meter_samples(ts)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS sources(source TEXT PRIMARY KEY,suffix TEXT)"
    )
    if not db.execute("SELECT 1 FROM sync WHERE key='ledger'").fetchone():
        if meter := credentials.get("meter"):
            key = source_key(meter)
            db.execute(
                "INSERT OR IGNORE INTO sources VALUES (?,?)",
                (key, meter[-4:] if len(meter) > 4 else "hidden"),
            )
            db.execute(
                """INSERT OR IGNORE INTO meter_samples
            SELECT ?,ts,wh,cents,estimated,'consumption' FROM readings""",
                (key,),
            )
        db.execute("INSERT INTO sync VALUES ('ledger',1)")
        db.commit()


def store(db, points):
    """Merge corrections per source so replaying one meter preserves its peers."""
    keys = {n: source_key(n) for n in {meter for meter, _ in points}}
    db.executemany(
        "INSERT OR IGNORE INTO sources VALUES (?,?)",
        [(k, n[-4:] if len(n) > 4 else "hidden") for n, k in keys.items()],
    )
    if points:
        times = [t for _, t in points]
        previous = {
            (k, t): r
            for k, t, r in db.execute(
                "SELECT source,ts,role FROM meter_samples WHERE ts BETWEEN ? AND ?",
                (min(times), max(times)),
            )
        }
        if any(
            previous.get((keys[n], t), v[3]) != v[3] for (n, t), v in points.items()
        ):
            raise ValueError("Measurement type changed for archived interval")
    db.executemany(
        """INSERT INTO meter_samples VALUES (?,?,?,?,?,?)
        ON CONFLICT(source,ts) DO UPDATE SET wh=excluded.wh,
        cents=coalesce(excluded.cents,meter_samples.cents),estimated=excluded.estimated,
        role=excluded.role""",
        ((keys[n], ts, *v) for (n, ts), v in points.items()),
    )


def aggregate(rows):
    """Compare full UTC-day profiles. Equal isolated intervals remain additive."""
    profiles = defaultdict(list)
    for source, ts, wh, cents, estimated in rows:
        profiles[source].append((ts, wh, cents, estimated))
    groups = defaultdict(list)
    for source, profile in profiles.items():
        signature = tuple((ts, wh) for ts, wh, _, _ in profile)
        # One matching sample is common. Hold exact repeated profiles for review.
        key = (
            signature
            if len(signature) >= 4 and any(wh for _, wh in signature)
            else source
        )
        groups[key].append(profile)
    buckets = defaultdict(list)
    duplicates = len(profiles) - len(groups)
    for copies in groups.values():
        for same in zip(*copies, strict=True):
            ts, wh, _, _ = same[0]
            prices = {item[2] for item in same if item[2] is not None}
            cents = prices.pop() if len(prices) == 1 else None
            buckets[ts].append((wh, cents, any(item[3] for item in same)))
    values = {}
    for ts, group in buckets.items():
        cents = [x[1] for x in group]
        values[ts] = (
            sum(x[0] for x in group),
            sum(cents) if None not in cents else None,
            any(x[2] for x in group),
        )
    return values, duplicates


def materialize(db, points):
    """Recompute whole affected days, independent of download batch boundaries."""
    if not points:
        return {}
    times = [t for _, t in points]
    rows = db.execute(
        """SELECT source,ts,wh,cents,estimated FROM meter_samples
        WHERE role='consumption' AND ts>=? AND ts<? ORDER BY ts,source""",
        (min(times) // 86400 * 86400, (max(times) // 86400 + 1) * 86400),
    )
    merged = {}
    for day, items in groupby(rows, lambda row: row[1] // 86400):
        values, count = aggregate(items)
        merged.update(values)
        db.execute(
            "INSERT OR REPLACE INTO sync VALUES (?,?)", (f"duplicates:{day}", count)
        )
    return merged


def reconcile(db, portal, raw, start, end, options, required):
    matched, points = streams(raw, portal.listed, portal.account, start, end, options)
    if required and not matched:
        raise ValueError("Selected account missing from recent export")
    store(db, points)
    return materialize(db, points)


def inventory(db, data):
    """Report the latest observed interval by source, without claiming physical status."""
    query = """SELECT suffix, min(ts), max(ts),role FROM sources JOIN meter_samples USING(source)
             GROUP BY source,role ORDER BY max(ts) DESC"""
    result = []
    rows = list(db.execute(query))
    for suffix, first, last, role in rows:
        result.append(
            {
                "meter": "••••" + suffix,
                "channel": role,
                "latest_observed": last == rows[0][2],
                "first": datetime.fromtimestamp(first, UTC).isoformat(),
                "last": datetime.fromtimestamp(last, UTC).isoformat(),
            }
        )
    data["inventory"] = result
    data["meter_count"] = db.execute("SELECT count(*) FROM sources").fetchone()[0]
    data["duplicate_days"] = db.execute(
        "SELECT count(*) FROM sync WHERE key LIKE 'duplicates:%' AND value>0"
    ).fetchone()[0]
    data["held_channels"] = sum(x["channel"] != "consumption" for x in result)
