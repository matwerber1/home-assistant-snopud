"""Local meter actions and durable, bounded gap recovery."""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, time, timedelta

from .intervals import PACIFIC
from .quality import gap_dates


def put(db, **values):
    db.executemany("INSERT OR REPLACE INTO sync VALUES (?,?)", values.items())
    db.commit()


def schedule(db, state, first, now, options, automatic=False):
    """Queue distinct affected dates. Retry unresolved automatic gaps weekly."""
    today = now.date()
    if state.get("manual") or state.get("blocked"):
        raise ValueError("Reimport queued or sign-in required.")
    if automatic and (
        not options.get("auto_recover", True)
        or state.get("gap_check") == today.isoformat()
    ):
        return 0
    dates = sorted(
        {
            d.isoformat()
            for d in gap_dates(db, now, options.get("gap_hours", 48))
            if d >= first
        }
    )
    if automatic:
        # Keep normal polling responsive. Only one extra day per daily review.
        attempted = json.loads(state.get("attempts", "{}"))
        cutoff = (today - timedelta(days=7)).isoformat()
        attempted = {k: v for k, v in attempted.items() if v > cutoff}
        dates = [d for d in dates if d not in attempted][:1]
        attempted.update(dict.fromkeys(dates, today.isoformat()))
        put(db, gap_check=today.isoformat(), attempts=json.dumps(attempted))
    if dates:
        put(
            db,
            manual=dates[0],
            until=dates[0],
            remaining=json.dumps(dates[1:]),
            automatic=int(automatic),
        )
    return len(dates)


def advance(db, state, end):
    """Advance one manual range or one queued gap date after a successful export."""
    more = end.isoformat() < state["until"]
    dates = json.loads(state.get("remaining", "[]"))
    following = (end + timedelta(days=1)).isoformat() if more else ""
    until = state["until"]
    if not more and dates:
        following = until = dates.pop(0)
    put(
        db,
        manual=following,
        until=until,
        remaining=json.dumps(dates),
        status="Reimporting" if following else "Reimport complete",
        failures=0,
        next=state["retry_at"],
        automatic=state.get("automatic", 0) if following else 0,
    )


def summarize(path, start, end, import_cost):
    """Return signed totals and exact coverage for inclusive Pacific dates."""
    left = int(datetime.combine(start, time.min, PACIFIC).timestamp())
    right = int(
        datetime.combine(end + timedelta(days=1), time.min, PACIFIC).timestamp()
    )
    with closing(sqlite3.connect(path)) as db:
        count, wh, n, cents, estimated = db.execute(
            "SELECT count(*),sum(wh),count(cents),sum(cents),sum(estimated) FROM readings WHERE ts>=? AND ts<?",
            (left, right),
        ).fetchone()
    expected = (right - left) // 900
    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "intervals": count,
        "expected_intervals": expected,
        "missing_intervals": expected - count,
        "estimated_intervals": estimated or 0,
        "energy_kwh": wh / 1000 if count else None,
        "priced_intervals": n if import_cost else 0,
        "cost_usd": cents / 100 if import_cost and count and n == count else None,
    }


def local_action(history, action):
    """Manage queues without triggering a refresh or resetting backoff."""
    now = datetime.now(PACIFIC)
    with closing(sqlite3.connect(history.path)) as db:
        state = dict(db.execute("SELECT * FROM sync"))
        if action == "cancel_reimport":
            put(
                db,
                status="Reimport canceled"
                if state.get("status") == "Reimporting"
                else state.get("status", "Waiting"),
                manual="",
                until="",
                remaining="[]",
                automatic=0,
                gap_check=now.date().isoformat(),
            )
        elif action == "recover_gaps":
            schedule(db, state, history.first, now, history.options)
        elif action == "sync" and (
            not state.get("failures")
            and not state.get("blocked")
            and state.get("status") == "Current"
        ):
            put(db, next=max(0, state.get("success", 0) + 60))
        return history.result(db, dict(db.execute("SELECT * FROM sync")), False)[0]


def progress(data, state, first, now):
    """Expose the initial import cursor separately from optional reimports."""
    days = (now.date() - first).days + 1
    if state.get("cursor") and state.get("first") == first.isoformat():
        cursor = datetime.fromisoformat(state["cursor"]).date()
        done = (cursor - first).days + int(
            cursor == now.date() and state.get("status") != "Importing"
        )
        data["progress"] = round(min(100, 100 * done / max(days, 1)), 1)
    else:
        data["progress"] = 0
    if state.get("next") and not state.get("blocked"):
        data["scheduled"] = datetime.fromtimestamp(state["next"], UTC)
    data["limited"] = (
        state.get("status") == "Paused: RateLimited"
        and state.get("next", 0) > now.timestamp()
    )
