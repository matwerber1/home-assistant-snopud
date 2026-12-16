"""Check account discovery, replacements, duplicate streams and migrations offline."""

import importlib
import json
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

package = ModuleType("offline_accounts")
package.__path__ = [str(Path(__file__).parents[1] / "custom_components/snopud")]
sys.modules["offline_accounts"] = package
portal = importlib.import_module("offline_accounts.portal")
discovery = importlib.import_module("offline_accounts.discovery")
history = importlib.import_module("offline_accounts.history")
intervals = importlib.import_module("offline_accounts.intervals")
ledger = importlib.import_module("offline_accounts.ledger")
today = datetime.now(intervals.PACIFIC).date()
day = timedelta(days=1)


def export(*rows):
    return "\n".join([",".join(intervals.HEADER), *rows])


def series(
    meter, values=(1, 2, 3, 4), account="101", when=today, rate="Residential Schedule 7"
):
    return [
        f"{when:%m/%d/%Y} 12:{i * 15:02d}:00 AM,{account},Test,Meter #{meter} - {rate},,,N,{n},$0.20"
        for i, n in enumerate(values)
    ]


def settings():
    markup = """<form id="downloadOptions"><input name="__RequestVerificationToken" value="dummy">
    <option value="3">15-Minute</option><label for="Meters_1__Selected">Meter #12345 (Electric)</label>
    <label for="Meters_2__Selected">Meter #999 (Water)</label>
    <label for="Meters_4__Selected">Meter #12345g (Electric)</label></form>/Usage/Download"""
    return json.dumps({"AjaxResults": [{"Value": markup}]})


def test_discovery(monkeypatch):
    client = portal.Portal({})
    monkeypatch.setattr(client, "authenticate", lambda: None)
    monkeypatch.setattr(client, "request", lambda path: settings())
    samples = iter([export(*series("12345")), export(*series("12345g", account="202"))])
    monkeypatch.setattr(client, "post", lambda *args: next(samples))
    assert client.discover() == {"101": {"12345"}, "202": {"12345g"}}
    assert {k for k in client.form if k.startswith("Meters")} == {
        "Meters[1].Selected",
        "Meters[4].Selected",
    }


def importer(tmp_path, body, **data):
    client = SimpleNamespace(
        credentials={"scope": "account", **data},
        account="101",
        listed={"12345", "67890", "12345g"},
        export=lambda a, b: body,
    )
    return history.History(tmp_path / "meter.db", client, today - day)


def test_replace_and_isolate(tmp_path):
    body = export(
        *series("12345", when=today - day),
        *series("67890"),
        *series("12345", account="999"),
    )
    h = importer(tmp_path, body)
    health, rows, _, _ = h.sync()
    assert not health["failures"] and health["meter_count"] == 2
    assert rows[-1][1:] == (10, 0.8, 20, 1.6)
    assert health["inventory"][0]["meter"] == "••••7890"
    with closing(sqlite3.connect(h.path)) as db:
        assert db.execute("select count(*) from meter_samples").fetchone() == (8,)


def test_duplicate_and_other_channels(tmp_path):
    h = importer(
        tmp_path, export(*series("12345"), *series("67890"), *series("12345g"))
    )
    health, rows, _, _ = h.sync()
    assert health["duplicate_days"] == health["held_channels"] == 1
    assert rows[0][1:] == (10, 0.8, 10, 0.8)


@pytest.mark.parametrize(
    "rate", ["Solar Production", "Inverter", "Energy received", "Net Metering"]
)
def test_non_consumption(tmp_path, rate):
    h = importer(
        tmp_path, export(*series("12345"), *series("67890", (3, 4, 5, 6), rate=rate))
    )
    health, rows, _, _ = h.sync()
    assert rows[0][1] == 10 and health["held_channels"] == 1


def test_replay_one_meter(tmp_path, monkeypatch):
    h = importer(tmp_path, export(*series("12345"), *series("67890", (1, 3, 5, 6))))
    monkeypatch.setattr(history, "time", lambda: 10000)
    assert h.sync()[1][0][1:] == (25, 1.6, 25, 1.6)
    h.acknowledge()
    h.portal.export = lambda *args: export(*series("67890", (1, 3, 5, 5)))
    monkeypatch.setattr(history, "time", lambda: 12000)
    assert h.sync()[1][0][1:] == (24, 1.6, 24, 1.6)
    h.acknowledge()
    monkeypatch.setattr(history, "time", lambda: 14000)
    assert not h.sync()[1]


def test_legacy_seed_is_idempotent(tmp_path):
    h = importer(tmp_path, export(*series("67890")), meter="12345")
    with closing(sqlite3.connect(h.path)) as db:
        db.executescript(
            "CREATE TABLE sync(key TEXT PRIMARY KEY,value); CREATE TABLE readings(ts INTEGER PRIMARY KEY,wh INTEGER,cents INTEGER,estimated INTEGER);"
        )
        history.ingest(
            db,
            intervals.parse(
                export(*series("12345", when=today - day)),
                "101",
                "12345",
                today - day,
                today,
            ),
        )
        db.commit()
    assert h.sync()[1][-1][3] == 20
    h.sync()
    with closing(sqlite3.connect(h.path)) as db:
        assert db.execute("select count(*) from meter_samples").fetchone() == (8,)


@pytest.mark.parametrize(
    "bad",
    [
        series("no-such-meter"),
        series("12345", account="202"),
        series("12345") + series("12345", (3, 3, 3, 3)),
    ],
)
def test_fail_closed(tmp_path, bad):
    h = importer(tmp_path, export(*bad))
    assert h.sync()[0]["failures"] == 1
    assert h.rows() == []
