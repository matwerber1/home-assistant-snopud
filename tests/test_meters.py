"""Test meter identity, Energy configuration and action routing offline."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest

path = Path(__file__).parents[1] / "custom_components/snopud/meters.py"
spec = spec_from_file_location("meters", path)
assert spec and spec.loader
meters = module_from_spec(spec)
spec.loader.exec_module(meters)


def test_identity():
    data = {"account": "123", "meter": "456"}
    key = meters.meter_key(data)
    assert meters.meter_key(dict(data, name="Home", email="changed")) == key
    assert meters.meter_key(dict(data, account="0123")) != key
    assert meters.meter_key(dict(data, meter="457")) != key
    assert meters.meter_key({"account": "12", "meter": "3456"}) != key


def test_actions():
    first = SimpleNamespace(entry_id="a", state=SimpleNamespace(value="loaded"))
    second = SimpleNamespace(entry_id="b", state=SimpleNamespace(value="loaded"))
    assert meters.select_entry([first], None) is first
    assert meters.select_entry([first, second], "b") is second
    second.state.value = "not_loaded"
    for target in (None, "unknown", "b"):
        with pytest.raises(ValueError):
            meters.select_entry([first, second], target)


def test_grid_preferences():
    sources = [{"type": "grid", "stat_energy_from": "snopud:a_energy"}]
    assert meters.should_add_grid([], "snopud:a", None)
    assert not meters.should_add_grid([], "snopud:a", False)
    assert not meters.should_add_grid(sources, "snopud:b", None)
    assert not meters.should_add_grid(sources, "snopud:a", True)
    assert meters.should_add_grid(sources, "snopud:b", True)


@pytest.fixture
def flow(monkeypatch):
    """Run actual config-flow methods with HA UI boundaries replaced."""
    import importlib
    import sys
    from types import ModuleType
    from unittest.mock import AsyncMock, Mock

    class Base:
        def __init_subclass__(cls, domain):
            assert domain == "snopud"

    package = ModuleType("mock_sno")
    package.__path__ = [str(path.parent)]
    monkeypatch.setitem(sys.modules, "mock_sno", package)
    monkeypatch.setitem(sys.modules, "voluptuous", Mock())
    ha = SimpleNamespace(config_entries=SimpleNamespace(ConfigFlow=Base))
    monkeypatch.setitem(sys.modules, "homeassistant", ha)
    monkeypatch.setitem(
        sys.modules, "homeassistant.core", SimpleNamespace(callback=lambda f: f)
    )
    monkeypatch.setitem(sys.modules, "homeassistant.helpers", Mock())
    monkeypatch.setitem(sys.modules, "mock_sno.options", Mock())
    module = importlib.import_module("mock_sno.config_flow")
    obj = module.SnoFlow()
    obj.hass = SimpleNamespace(data={}, async_add_executor_job=AsyncMock())
    obj.async_set_unique_id = AsyncMock()
    obj._abort_if_unique_id_configured = Mock()
    obj.async_abort = lambda reason: reason
    obj.async_create_entry = lambda **kw: kw
    obj.async_update_reload_and_abort = lambda entry, **kw: kw
    obj.show_login = lambda entry, reauth, errors, submitted: errors
    existing = SimpleNamespace(
        title="Home", data={"account": "123", "meter": "456", "start": "2024-01-01"}
    )
    obj._async_current_entries = lambda: [existing]
    return obj, existing


def test_setup_and_legacy_duplicate(flow):
    import asyncio

    obj, _ = flow
    client = SimpleNamespace(credentials={"email": "x@example.invalid"})
    obj.client = client
    obj.hass.data["snopud"] = {}
    key = meters.meter_key({"account": "123"})
    obj.choices = {key: "123"}
    obj.found = {"123": {"456"}}
    assert asyncio.run(obj.async_step_account()) == "already_configured"
    obj.hass.async_add_executor_job.assert_not_called()
    key = meters.meter_key({"account": "789"})
    obj.choices[key] = "789"
    obj.found["789"] = {"001", "002"}
    values = {
        "account": key,
        "name": "Workshop",
        "start": "2024-01-01",
        "import_cost": True,
        "include_estimates": True,
        "add_to_energy": False,
    }
    result = asyncio.run(obj.async_step_account(values))
    assert result["title"] == "Workshop"
    assert result["data"]["account"] == "789" and "meter" not in result["data"]
    obj.async_set_unique_id.assert_awaited_with(key)
    assert obj.hass.data["snopud"]["validated"][key] is client


def test_reconfigure_and_reauth(flow):
    import asyncio

    obj, existing = flow
    result = asyncio.run(
        obj.configure({"start": "2023-01-01", "meter": "changed"}, existing)
    )
    assert result["data_updates"] == {"start": "2023-01-01", "generation": 1}
    obj.hass.data["snopud"]["after"] = 0
    result = asyncio.run(
        obj.configure({"email": "test@example.invalid"}, existing, True)
    )
    assert result["reason"] == "reauth_successful"
    assert "add_to_energy" not in result["data_updates"]


@pytest.mark.parametrize(
    "name,error", [("  ", "blank_name"), (" home ", "duplicate_name")]
)
def test_invalid_name(flow, name, error):
    obj, existing = flow
    assert obj.errors({**existing.data, "name": name}, None) == {"name": error}
