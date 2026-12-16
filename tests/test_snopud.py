"""Exercise the importer offline, with no HA runtime or personal data."""

import importlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

package = ModuleType("offline_sno")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/snopud")]
sys.modules["offline_sno"] = package
history = importlib.import_module("offline_sno.history")
intervals = importlib.import_module("offline_sno.intervals")
portal = importlib.import_module("offline_sno.portal")
forms = importlib.import_module("offline_sno.forms")
today = datetime.now(intervals.PACIFIC).date()
day = timedelta(days=1)


def sample(start, usage="0.125"):
    rows = [",".join(intervals.HEADER)]
    for minute in [0, 15, 30, 45]:
        rows.append(
            f'{start:%m/%d/%Y} 12:{minute:02}:00 AM,123,"Test, User",Meter #456 - Example rate,,,N,{usage},$0.02'
        )
    return "\n".join(rows)


class Fake:
    account = "123"
    meter = "456"

    def __init__(self):
        self.credentials = {}

    calls = 0
    failure = None
    usage = "0.125"

    def export(self, start, end):
        self.calls += 1
        if self.failure:
            raise self.failure
        return sample(start, self.usage)


def test_replay_correction_and_restart(tmp_path, monkeypatch):
    fake = Fake()
    db = history.History(tmp_path / "cache.db", fake, today - day)
    monkeypatch.setattr(history, "time", lambda: 10000)
    data, hours, wait, _ = db.sync()
    assert wait == 1800
    assert data["power"] == 500
    assert hours[0][1:] == (0.5, 0.08, 0.5, 0.08)
    assert db.sync()[1] == hours
    assert fake.calls == 1
    db.acknowledge()
    monkeypatch.setattr(history, "time", lambda: 12000)
    assert not db.sync()[1]
    fake.usage = "0.250"
    monkeypatch.setattr(history, "time", lambda: 14000)
    assert db.sync()[1][0][1:] == (1, 0.08, 1, 0.08)


@pytest.mark.parametrize(
    ("failure", "delay"),
    [
        (portal.RateLimited(9000), 9000),
        (TimeoutError(), 1800),
        (portal.RateLimited(5), 3600),
    ],
)
def test_cooldown(tmp_path, monkeypatch, failure, delay):
    fake = Fake()
    fake.failure = failure
    db = history.History(tmp_path / "cache.db", fake, today)
    monkeypatch.setattr(history, "time", lambda: 1000)
    assert db.sync()[2] == delay
    db.sync()
    assert fake.calls == 1
    monkeypatch.setattr(history, "time", lambda: 1001 + delay)
    assert db.sync()[2] >= 3600


def test_bad_login_stops(tmp_path, monkeypatch):
    fake = Fake()
    fake.failure = portal.AuthenticationRequired()
    db = history.History(tmp_path / "cache.db", fake, today)
    assert db.sync()[3]
    monkeypatch.setattr(history, "time", lambda: 10**10)
    assert db.sync()[3]
    assert fake.calls == 1
    fake.credentials = {"generation": 1}
    fake.failure = None
    assert not db.sync()[3]
    assert fake.calls == 2


def test_plan():
    first = today - 120 * day
    assert history.plan({}, first, today) == (first, first + 29 * day)
    state = {"first": str(first), "cursor": str(today)}
    assert history.plan(state, first, today) == (today - 30 * day, today)
    state["review"] = str(today)
    assert history.plan(state, first, today) == (today - day, today)


@pytest.mark.parametrize("label", ["Meter #456", "Meter #456 - Time of use"])
def test_rate_change_or_no_rate(label):
    body = sample(today).replace("Meter #456 - Example rate", label, 2)
    points = intervals.parse(body, "123", "456", today, today)
    assert len(points) == 4
    assert all(point == (125, 2, False) for point in points.values())


@pytest.mark.parametrize(
    ("original", "replacement"),
    [(",123,", ",124,"), ("#456", "#4560"), ("#456", "#0456"), ("#456", "#456A")],
)
def test_reject_mixed_identities(original, replacement):
    body = sample(today).replace(original, replacement, 1)
    with pytest.raises(ValueError, match="Unexpected meter"):
        intervals.parse(body, "123", "456", today, today)


def test_missing_interval():
    points = intervals.parse(sample(today), "123", "456", today, today)
    assert not list(intervals.hourly([(t, *v) for t, v in list(points.items())[:3]]))


def test_form():
    html = """<form id="downloadOptions"><input name="__RequestVerificationToken" value="dummy">
    <option value="3">15-Minute</option><label for="Meters_1__Selected">Meter #456 (Electric)</label>
    <input name="Meters[0].Selected" type="checkbox" checked></form>/Usage/Download"""
    settings = forms.download(json.dumps({"AjaxResults": [{"Value": html}]}), "456")
    assert "Meters[0].Selected" not in settings
    assert settings["Meters[1].Selected"] == "true"
    assert settings["SelectedInterval"] == "3"
    assert sum(k.endswith(".Checked") for k in settings) == 9


def test_reimport_respects_cooldown_and_keeps_checkpoint(tmp_path, monkeypatch):
    fake = Fake()
    db = history.History(tmp_path / "cache.db", fake, today - 12 * day)
    monkeypatch.setattr(history, "time", lambda: 10000)
    db.sync()
    db.queue(today - 9 * day, today - day)
    with pytest.raises(ValueError):
        db.queue(today, today)
    assert db.sync()[0]["queued"]
    assert fake.calls == 1
    monkeypatch.setattr(history, "time", lambda: 11801)
    data, _, wait, _ = db.sync()
    assert not data["queued"] and wait == 15
    assert fake.calls == 2
    assert data["missing"] >= 280


def test_audit_repair_both_series(tmp_path):
    quality = importlib.import_module("offline_sno.quality")
    db = history.History(tmp_path / "db", Fake(), today)
    _, rows, _, _ = db.sync()
    t, wh, cost, total, amount = rows[0]
    records = {"s_energy": [{"start": t.timestamp(), "state": wh, "sum": total}]}
    assert quality.differences(rows, records, "s") == rows
    records["s_cost"] = [{"start": t.timestamp(), "state": cost, "sum": amount}]
    assert not quality.differences(rows, records, "s")
    records["s_cost"][0]["sum"] = 0
    assert quality.differences(rows, records, "s") == rows


def test_learning_and_persistent_gap(tmp_path):
    import sqlite3
    from contextlib import closing

    quality = importlib.import_module("offline_sno.quality")
    now = datetime.now(intervals.PACIFIC)
    with closing(sqlite3.connect(tmp_path / "db")) as db:
        db.execute("create table readings(ts integer,estimated integer)")
        start = int(now.timestamp()) - 100 * 86400
        db.executemany(
            "insert into readings values (?,?)", [(start, 1), (start + 1800, 0)]
        )
        data = {"delay": 60}
        quality.measure(db, data, now, False)
        assert data["stale"] is None and data["estimated"] == 1
        assert data["missing"] == data["persistent_gaps"] == 1
        db.executemany(
            "insert into lag values (?,?)", [(start + i * 1800, 60) for i in range(673)]
        )
        data["delay"] = 999
        quality.measure(db, data, now, False)
        assert data["stale"]
        data["delay"] = 45
        quality.measure(db, data, now, False)
        assert not data["stale"]


def test_diagnostics_allowlist():
    import asyncio
    from types import SimpleNamespace

    diag = importlib.import_module("offline_sno.diagnostics")
    obj = SimpleNamespace(
        health={"password": "dummy", "account": "dummy", "status": "Current"},
        checked=None,
        repaired=0,
    )
    result = asyncio.run(
        diag.async_get_config_entry_diagnostics(None, SimpleNamespace(runtime_data=obj))
    )
    assert result["health"] == {"status": "Current"}


@pytest.mark.parametrize("credit", ["-0.02", "$-0.02", "-$0.02", "($0.02)", "(0.02)"])
def test_credit_without_negative_usage(credit):
    body = sample(today).replace("$0.02", credit)
    points = intervals.parse(body, "123", "456", today, today)
    assert len(points) == 4
    assert all(point == (125, -2, False) for point in points.values())


@pytest.mark.parametrize(
    "invalid",
    ["--1", "(-1)", "-$-1", "$$1", "1 CR", "NaN", "Infinity", "-0.001", "1e5"],
)
def test_invalid_credit(invalid):
    with pytest.raises(ValueError):
        intervals.scaled(invalid, 100)


def test_signed_history(tmp_path, monkeypatch):
    fake = Fake()
    first = today - day
    positive = sample(first)
    negative = (
        sample(first, "-0.250").replace("$0.02", "($0.04)").replace(" 12:", " 03:")
    )
    body = positive + "\n" + negative.split("\n", 1)[1]
    monkeypatch.setattr(fake, "export", lambda start, end: body)
    path = tmp_path / "signed.db"
    db = history.History(path, fake, first)
    data, hours, _, _ = db.sync()
    assert data["power"] == -1000
    assert data["cost"] == -0.04
    assert hours[0][1:] == (0.5, 0.08, 0.5, 0.08)
    assert hours[1][1:] == (-1, -0.16, -0.5, -0.08)
    assert history.History(path, fake, first).rows() == hours


def test_meter_sessions_and_rate_limit(monkeypatch):
    gate = portal.RequestGate()
    a = portal.Portal({"meter": "1"}, gate)
    b = portal.Portal({"meter": "2"}, gate)
    assert "opener" not in vars(a) and "opener" not in vars(b)
    assert a.opener is a.opener and a.opener is not b.opener
    delays = []
    monkeypatch.setattr(portal.time, "sleep", delays.append)
    monkeypatch.setattr(portal.time, "monotonic", lambda: 100)
    monkeypatch.setattr(a, "_request", lambda *args: "first")
    assert a.request("/") == "first"

    def throttle(*args):
        raise portal.RateLimited(7200)

    monkeypatch.setattr(b, "_request", throttle)
    with pytest.raises(portal.RateLimited):
        b.request("/")
    assert delays[-1] == 2
    with pytest.raises(portal.RateLimited, match="7200"):
        a.request("/")


def test_separate_archives(tmp_path):
    class Second(Fake):
        meter = "987"

        def export(self, start, end):
            return sample(start, "0.250").replace("#456", "#987")

    a = history.History(tmp_path / "a.db", Fake(), today)
    b = history.History(tmp_path / "b.db", Second(), today)
    assert a.sync()[0]["power"] == 500
    assert b.sync()[0]["power"] == 1000
    assert a.rows()[0][1] == 0.5
    assert b.rows()[0][1] == 1


def test_dashboard_rejects_account_substring(monkeypatch):
    client = portal.Portal({"account": "123", "email": "", "password": ""})
    monkeypatch.setattr(portal, "login", lambda *args: {})
    monkeypatch.setattr(client, "request", lambda *args, **kwargs: "Account 1234")
    with pytest.raises(portal.AuthenticationRequired):
        client.connect()
