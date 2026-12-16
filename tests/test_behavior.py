"""Synthetic, local-only coverage of archive policy and queue behavior."""

import importlib
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

package = ModuleType("meter_policy")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/snopud")]
sys.modules["meter_policy"] = package
archive = importlib.import_module("meter_policy.archive")
history = importlib.import_module("meter_policy.history")
quality = importlib.import_module("meter_policy.quality")
intervals = importlib.import_module("meter_policy.intervals")
today = datetime.now(intervals.PACIFIC).date()
day = timedelta(days=1)


def sample(start, price="", flag="N"):
    return (
        ",".join(intervals.HEADER)
        + "\n"
        + "\n".join(
            f"{start:%m/%d/%Y} 12:{m:02}:00 AM,123,Test,Meter #456,,,{flag},0.125,{price}"
            for m in (0, 15, 30, 45)
        )
    )


def meter(tmp_path, **options):
    client = SimpleNamespace(
        credentials={},
        account="123",
        meter="456",
        export=lambda start, end: sample(start),
    )
    return history.History(tmp_path / "meter.db", client, today - 12 * day, options)


def test_missing_price_and_late_correction(tmp_path, monkeypatch):
    h = meter(tmp_path)
    monkeypatch.setattr(history, "time", lambda: 10000)
    data, hours, _, _ = h.sync()
    assert hours[0][1:] == (0.5, None, 0.5, None)
    assert data["cost"] is None and data["progress"] == 100
    assert not quality.differences(
        hours,
        {"s_energy": [{"start": hours[0][0].timestamp(), "state": 0.5, "sum": 0.5}]},
        "s",
    )
    h.queue(h.first, h.first)
    h.portal.export = lambda start, end: sample(start, "-$0.02")
    monkeypatch.setattr(history, "time", lambda: 12000)
    assert h.sync()[1][0][1:] == (0.5, -0.08, 0.5, -0.08)
    usage = archive.summarize(h.path, h.first, h.first, True)
    assert usage["cost_usd"] == -0.08 and usage["missing_intervals"] == 92
    assert archive.summarize(h.path, h.first, h.first, False)["cost_usd"] is None
    assert meter(tmp_path, import_cost=False).rows()[0][2] is None


def test_cost_policy():
    def parse(raw, **options):
        return intervals.parse(raw, "123", "456", today, today, options)

    assert not parse(sample(today), missing_cost="skip")
    assert not parse(sample(today, "0", "Y"), include_estimates=False)
    assert len(parse(sample(today, "bad"), import_cost=False)) == 4
    assert (
        len(parse("\n".join(r.rsplit(",", 1)[0] for r in sample(today).splitlines())))
        == 4
    )
    assert next(iter(parse(sample(today, "$0")).values()))[1] == 0
    mixed = sample(today, "$1").replace("$1", "", 1)
    points = parse(mixed)
    assert next(iter(intervals.hourly([(t, *v) for t, v in points.items()])))[2] is None


@pytest.mark.parametrize(
    ("when", "count"), [(date(2025, 3, 9), 92), (date(2025, 11, 2), 100)]
)
def test_dst_usage(tmp_path, when, count):
    h = meter(tmp_path)
    h.sync()
    result = archive.summarize(h.path, when, when, True)
    assert result["expected_intervals"] == count
    assert result["energy_kwh"] is None


def test_manual_queue_restart_and_cancel(tmp_path, monkeypatch):
    h = meter(tmp_path, auto_recover=False)
    monkeypatch.setattr(history, "time", lambda: 10000)
    h.sync()
    with closing(sqlite3.connect(h.path)) as db:
        history.ingest(
            db, intervals.parse(sample(h.first + 4 * day), "123", "456", h.first, today)
        )
        db.commit()
    assert archive.local_action(h, "recover_gaps")["queued"]
    resumed = meter(tmp_path, auto_recover=False)
    assert resumed.sync()[0]["queued"]
    monkeypatch.setattr(history, "time", lambda: 12000)
    assert resumed.sync()[0]["queued"]
    before = resumed.rows()
    assert not archive.local_action(resumed, "cancel_reimport")["queued"]
    assert not meter(tmp_path).sync()[0]["queued"]
    assert resumed.rows() == before


def test_auto_recovery_limit_and_disabled(tmp_path):
    h = meter(tmp_path)
    h.sync()
    now = datetime.now(intervals.PACIFIC)
    with closing(sqlite3.connect(h.path)) as db:
        history.ingest(
            db, intervals.parse(sample(h.first + 4 * day), "123", "456", h.first, today)
        )
        db.commit()
        state = dict(db.execute("SELECT * FROM sync"))
        assert (
            archive.schedule(db, state, h.first, now, {"auto_recover": False}, True)
            == 0
        )
        assert archive.schedule(db, state, h.first, now, {}, True) == 1
        state = dict(db.execute("SELECT * FROM sync"))
        assert state["manual"] == state["until"]
        archive.advance(db, {**state, "retry_at": 0}, h.first)
        state = dict(db.execute("SELECT * FROM sync"))
        assert archive.schedule(db, state, h.first, now, {}, True) == 0
        assert archive.schedule(db, state, h.first, now + day, {}, True) == 1
        assert dict(db.execute("SELECT * FROM sync"))["manual"] != h.first.isoformat()


def test_frequency_independent_staleness(tmp_path):
    h = meter(tmp_path)
    h.sync()
    now = datetime.now(intervals.PACIFIC)
    with closing(sqlite3.connect(h.path)) as db:
        db.executemany(
            "INSERT OR REPLACE INTO lag VALUES (?,?)",
            [(int((now - i * day).timestamp()), 30) for i in range(16)],
        )
        data = {"delay": 240}
        quality.measure(db, data, now, False)
        assert data["stale"]
        quality.measure(
            db, data, now, False, {"stale_mode": "custom", "stale_hours": 5}
        )
        assert not data["stale"]
        quality.measure(db, data, now, False, {"stale_mode": "disabled"})
        assert data["stale"] is None


def test_manual_sync_respects_backoff(tmp_path, monkeypatch):
    h = meter(tmp_path)
    monkeypatch.setattr(history, "time", lambda: 10000)
    h.sync()
    assert archive.local_action(h, "sync")["next"] == 10060

    def limited(start, end):
        raise history.RateLimited(7200)

    h.portal.export = limited
    monkeypatch.setattr(history, "time", lambda: 10100)
    h.sync()
    assert archive.local_action(h, "sync")["next"] == 17300


def test_long_review_batches():
    first = today - 150 * day
    state = {"cursor": str(today), "first": str(first)}
    a, b = history.plan(state, first, today, 90)
    assert a == today - 90 * day and b == a + 30 * day
    state.update(review_date=str(today), review_cursor=str(b + day))
    assert history.plan(state, first, today, 90)[0] == b + day


def test_failed_automatic_recovery_releases_queue(tmp_path, monkeypatch):
    h = meter(tmp_path)
    monkeypatch.setattr(history, "time", lambda: 10000)
    h.sync()
    with closing(sqlite3.connect(h.path)) as db:
        archive.put(db, automatic=1, manual=str(h.first), until=str(h.first))

    def fail(start, end):
        raise TimeoutError

    h.portal.export = fail
    monkeypatch.setattr(history, "time", lambda: 12000)
    result = h.sync()[0]
    assert not result["queued"] and result["failures"] == 1
    assert result["next"] > 12000
