"""Test the same offline archive queries the panel sends."""

import importlib
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

module = ModuleType("archive_ui")
module.__path__ = [str(Path(__file__).parents[1] / "custom_components/snopud")]
sys.modules[module.__name__] = module
ui = importlib.import_module("archive_ui.explorer")
ledger = importlib.import_module("archive_ui.ledger")
DAY = "2026-11-01"
QUERY = {"start": DAY, "end": DAY, "unit": "hour", "compare": True}


@pytest.fixture
def archive(tmp_path):
    portal = SimpleNamespace(
        credentials={"account": "123456789"}, listed={"10000001", "99999999"}
    )
    path = tmp_path / "fake.db"
    ts = ui.midnight(date.fromisoformat(DAY))
    with sqlite3.connect(path) as db:
        db.executescript(
            "CREATE TABLE sync(key TEXT PRIMARY KEY,value); CREATE TABLE readings(ts INTEGER PRIMARY KEY,wh,cents,estimated);"
        )
        ledger.prepare(db, {})
        samples = {
            ("10000001", ts): (250, 6, 0, "consumption"),
            ("10000001", ts + 900): (-125, -2, 1, "consumption"),
            ("70000002", ts + 1800): (500, None, 0, "unclassified"),
        }
        ledger.store(db, samples)
        rows = ledger.materialize(db, samples)
        db.executemany(
            "INSERT INTO readings VALUES(?,?,?,?)", [(t, *v) for t, v in rows.items()]
        )
    return SimpleNamespace(path=path, account_mode=True, portal=portal, cost=True)


def test_repeated_hour_and_signed_totals(archive):
    before = archive.path.read_bytes()
    result = ui.report(archive, QUERY)
    assert before == archive.path.read_bytes()
    assert len(result["previous"]["rows"]) == 24
    rows = result["current"]["rows"]
    assert len(rows) == 25
    assert rows[1]["time"].endswith("01:00-07:00")
    assert rows[2]["time"].endswith("01:00-08:00")
    assert result["current"]["total"] == {
        "wh": 125,
        "cents": 4,
        "missing": 98,
        "count": 2,
        "estimated": 1,
        "negative": 1,
    }
    assert rows[3]["wh"] is None


def test_meter_privacy_and_unclassified(archive):
    result = ui.report(archive, QUERY)
    assert result["account"] == "••••6789"
    assert {m["label"] for m in result["meters"]} == {"••••0001", "••••0002"}
    data = ui.report(archive, dict(QUERY, reveal=True))
    assert data["account"] == "123456789"
    assert "99999999" not in json.dumps(data)
    assert {m["label"] for m in data["meters"]} == {"10000001", "••••0002"}
    source = next(m["id"] for m in data["meters"] if m["role"] == "unclassified")
    single = ui.report(archive, dict(QUERY, source=source, unit="interval"))
    assert len(single["current"]["rows"]) == 100
    assert single["current"]["total"]["wh"] == 500
    assert single["current"]["total"]["cents"] is None


def test_hidden_cost_and_legacy(archive):
    archive.account_mode = False
    archive.portal.credentials["meter"] = "10000001"
    archive.cost = False
    result = ui.report(archive, dict(QUERY, unit="month"))
    assert result["meters"][0]["label"] == "••••0001"
    assert result["current"]["rows"][0]["cents"] is None
    assert result["current"]["rows"][0]["wh"] == 125


def test_spring_forward(archive):
    spring = ui.report(
        archive, {"start": "2026-03-08", "end": "2026-03-08", "unit": "day"}
    )
    assert spring["current"]["rows"][0]["missing"] == 92


@pytest.mark.parametrize(
    "changed", [{"end": "2026-01-01"}, {"end": "2027-12-01"}, {"source": "unknown"}]
)
def test_invalid_query(archive, changed):
    with pytest.raises(ValueError):
        ui.report(archive, QUERY | changed)
