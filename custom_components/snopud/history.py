"""Durable scheduling, import checkpoints and local quarter-hour history."""

import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from time import time

from .archive import advance, progress, put, schedule
from .intervals import PACIFIC, hourly, parse
from .ledger import inventory, prepare, reconcile
from .portal import AuthenticationRequired, RateLimited
from .quality import measure

DAY = timedelta(days=1)


def plan(state, first, today, window=30):
    """Return one inclusive range per operation, resuming after outages."""
    cursor = date.fromisoformat(state.get("cursor", first.isoformat()))
    if first.isoformat() != state.get("first"):
        cursor = first
    if (
        cursor < today - DAY
        or "cursor" not in state
        or first.isoformat() != state.get("first")
    ):
        return cursor, min(today, cursor + 29 * DAY)
    if state.get("review") != today.isoformat():
        start = max(first, today - window * DAY)
        if state.get("review_date") == today.isoformat() and state.get("review_cursor"):
            start = max(start, date.fromisoformat(state["review_cursor"]))
        return start, min(today, start + 30 * DAY)
    return max(first, today - DAY), today


def snapshot(db, now):
    latest = db.execute(
        "SELECT ts,wh,cents FROM readings ORDER BY ts DESC LIMIT 1"
    ).fetchone()
    if not latest:
        return {}
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    wh, cents = db.execute(
        "SELECT sum(wh),CASE WHEN count(cents)=count(*) THEN sum(cents) END FROM readings WHERE ts>=?",
        (midnight,),
    ).fetchone()
    end = datetime.fromtimestamp(latest[0] + 900, UTC)
    return {
        "energy": latest[1] / 1000,
        "cost": latest[2] / 100 if latest[2] is not None else None,
        "power": latest[1] * 4,
        "today_energy": wh / 1000 if wh is not None else None,
        "today_cost": cents / 100 if cents is not None else None,
        "reading": end,
        "delay": max(0, round((now.astimezone(UTC) - end).total_seconds() / 60)),
    }


def ingest(db, points, *, retain_cost=True):
    """Track earliest change until both Recorder series have been submitted."""
    dirty = None
    for ts, point in points.items():
        prior = db.execute(
            "SELECT wh,cents,estimated FROM readings WHERE ts=?", (ts,)
        ).fetchone()
        if retain_cost and prior and point[1] is None:
            point = (point[0], prior[1], point[2])
        if prior != point:
            db.execute("INSERT OR REPLACE INTO readings VALUES (?,?,?,?)", (ts, *point))
            dirty = min(ts, dirty if dirty is not None else ts)
    if dirty is not None:
        db.execute(
            "INSERT INTO sync VALUES ('dirty',?) ON CONFLICT(key) DO UPDATE SET value=min(value,excluded.value)",
            (dirty // 3600 * 3600,),
        )


class History:
    def __init__(self, path, portal, first, options=None):
        self.options = options or {}
        self.cost = self.options.get("import_cost", True)
        self.path = path
        self.portal = portal
        self.account_mode = portal.credentials.get("scope") == "account"
        self.first = first

    def queue(self, start, end):
        """Queue a bounded historical range without bypassing the cooldown."""
        with closing(sqlite3.connect(self.path)) as db:
            state = dict(db.execute("SELECT * FROM sync"))
            if (state.get("manual") and not state.get("automatic")) or state.get(
                "blocked"
            ):
                raise ValueError
            put(
                db,
                manual=start.isoformat(),
                until=end.isoformat(),
                automatic=0,
                remaining="[]",
            )

    def rows(self, since=0):
        with closing(sqlite3.connect(self.path)) as db:
            return [
                h if self.cost else (h[0], h[1], None, h[3], None)
                for h in hourly(
                    db.execute("SELECT ts,wh,cents FROM readings ORDER BY ts")
                )
                if h[0].timestamp() >= since
            ]

    def sync(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS sync(key TEXT PRIMARY KEY,value);
            CREATE TABLE IF NOT EXISTS readings(ts INTEGER PRIMARY KEY,wh INTEGER,cents INTEGER,estimated INTEGER);
            """)
            if self.account_mode:
                prepare(db, self.portal.credentials)
            now = datetime.now(PACIFIC)
            state = dict(db.execute("SELECT * FROM sync"))
            if state.get("automatic") and not self.options.get("auto_recover", True):
                put(db, manual="", automatic=0, remaining="[]")
                state = dict(db.execute("SELECT * FROM sync"))
            previous = state.get("success")
            generation = self.portal.credentials.get("generation", 0)
            if generation != state.get("generation", 0):
                if state.get("blocked"):
                    put(db, blocked=0, next=0)
                put(db, generation=generation)
                state = dict(db.execute("SELECT * FROM sync"))
            if (
                state.get("next", 0) <= time()
                and not state.get("blocked")
                and self.first <= now.date()
            ):
                self.fetch(db, state, now.date())
                state = dict(db.execute("SELECT * FROM sync"))
            return self.result(db, state, state.get("success") != previous)

    def result(self, db, state, changed):
        now = datetime.now(PACIFIC)
        data = snapshot(db, now)
        data["status"] = state.get("status", "Waiting")
        data["failures"] = state.get("failures", 0)
        data["next"] = state.get("next")
        data["queued"] = bool(state.get("manual"))
        if state.get("success"):
            data["sync"] = datetime.fromtimestamp(state["success"], UTC)
        sampled = data["status"] == "Current" and changed
        if not self.cost:
            data["cost"] = data["today_cost"] = None
        if self.account_mode:
            inventory(db, data)
        progress(data, state, self.first, now)
        measure(db, data, now, sampled, self.options)
        if (
            sampled
            and data.get("persistent_gaps")
            and schedule(db, state, self.first, now, self.options, True)
        ):
            data["queued"] = True
        hours = self.rows(state["dirty"]) if "dirty" in state else []
        return data, hours, state.get("next", 0) - time(), state.get("blocked", False)

    def acknowledge(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("DELETE FROM sync WHERE key='dirty'")
            db.commit()

    def fetch(self, db, state, today):
        window = self.options.get("review_days", 30)
        start, end = plan(state, self.first, today, window)
        state["reviewing"] = (
            state.get("first") == self.first.isoformat()
            and state.get("cursor", "") >= (today - DAY).isoformat()
            and state.get("review") != today.isoformat()
        )
        if state.get("manual"):
            start = date.fromisoformat(state["manual"])
            end = min(date.fromisoformat(state["until"]), start + 29 * DAY)
        put(db, next=time() + 1800, status="Request pending")
        try:
            raw = self.portal.export(start, end)
            if self.account_mode:
                required = end == today and not state.get("manual") and start < today
                points = reconcile(
                    db, self.portal, raw, start, end, self.options, required
                )
            else:
                points = parse(
                    raw,
                    self.portal.account,
                    self.portal.meter,
                    start,
                    end,
                    self.options,
                )
                if (
                    not points
                    and end == today
                    and len(raw.splitlines()) <= 1
                    and not state.get("manual")
                ):
                    raise ValueError
            ingest(db, points, retain_cost=not self.account_mode)
            self.complete(db, state, start, end, today)
        except sqlite3.Error:
            raise
        except AuthenticationRequired:
            db.rollback()
            self.portal.form = None
            put(db, blocked=1, status="Check login")
        except Exception as error:  # noqa: BLE001 - never expose portal content
            self.failure(db, state, error)

    def complete(self, db, state, start, end, today):
        if state.get("manual"):
            advance(db, {**state, "retry_at": time() + 15}, end)
            return
        if state["reviewing"] and end < today:
            put(
                db,
                review_date=today.isoformat(),
                review_cursor=(end + DAY).isoformat(),
                failures=0,
                status="Reviewing",
                next=time() + 15,
            )
            return
        put(
            db,
            first=self.first.isoformat(),
            cursor=min(today, end + DAY).isoformat(),
            success=time(),
            failures=0,
            status="Current" if end == today else "Importing",
            next=time() + (1800 if end == today else 15),
            review=today.isoformat()
            if (
                state["reviewing"]
                or start
                <= max(today - self.options.get("review_days", 30) * DAY, self.first)
            )
            and end == today
            else state.get("review", ""),
        )

    def failure(self, db, state, error):
        db.rollback()
        self.portal.form = None
        failures = state.get("failures", 0) + 1
        delay = 1800 * 2 ** min(4, failures - 1)
        if isinstance(error, RateLimited):
            delay = max(3600, delay, error.args[0])
        put(
            db,
            next=time() + delay,
            failures=failures,
            status="Paused: " + type(error).__name__,
            **(
                {"manual": "", "automatic": 0, "remaining": "[]"}
                if state.get("automatic")
                else {}
            ),
        )
