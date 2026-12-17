"""Exercise Home Assistant APIs with synthetic data and no network requests."""

import asyncio
import tempfile
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import yaml
from homeassistant import loader
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import issue_registry
from homeassistant.helpers.service import _SERVICES_SCHEMA

from custom_components.snopud import (
    Importer,
    async_setup,
    binary_sensor,
    button,
    intervals,
    issues,
    options,
    sensor,
    update_scope,
)
from custom_components.snopud.config_flow import SnoFlow
from custom_components.snopud.device import sync_link
from custom_components.snopud.services import ACTIONS


def fake_entry():
    return ConfigEntry(
        subentries_data=(),
        domain="snopud",
        version=1,
        minor_version=1,
        title="Home",
        unique_id="x",
        source="user",
        discovery_keys=MappingProxyType({}),
        data={
            "account": "123",
            "scope": "account",
            "start": "2025-01-01",
            "add_to_energy": True,
        },
        options={},
        state=ConfigEntryState.LOADED,
    )


async def grid_check(obj):
    manager = AsyncMock()
    manager.data = {}
    with patch("custom_components.snopud.async_get_manager", return_value=manager):
        await obj.grid()
        manager.data = manager.async_update.call_args.args[0]
        await obj.grid()
        assert manager.async_update.call_count == 1
        obj.history.cost = False
        obj.prefix = "snopud:second"
        await obj.grid()
        assert manager.async_update.call_count == 2


async def actions(hass, obj):
    async def call(action, **params):
        return await hass.services.async_call(
            "snopud", action, params, blocking=True, return_response=True
        )

    body = (
        ",".join(intervals.HEADER)
        + "\n"
        + "\n".join(
            f"01/01/2025 12:{m:02d}:00 AM,123,Test,Meter #456,,,N,0.125,"
            for m in (0, 15, 30, 45)
        )
    )
    with patch.object(obj.history.portal, "export", return_value=body):
        obj.history.portal.account = "123"
        obj.history.portal.meter = None
        obj.history.portal.listed = {"456"}
        await hass.async_add_executor_job(obj.history.sync)
    usage = await call("get_usage", start_date="2025-01-01", end_date="2025-01-01")
    assert usage["energy_kwh"] == 0.5 and usage["cost_usd"] is None
    assert (await call("check_gaps"))["intervals"] == 4
    for command in ("recover_gaps", "cancel_reimport"):
        await hass.services.async_call("snopud", command, {}, blocking=True)
    with patch.object(obj, "async_request_refresh", new_callable=AsyncMock) as refresh:
        await hass.services.async_call("snopud", "sync", {}, blocking=True)
        refresh.assert_awaited_once()
    recorder = AsyncMock()
    recorder.async_add_executor_job.return_value = {}
    with (
        patch(
            "custom_components.snopud.statistics.get_instance", return_value=recorder
        ),
        patch(
            "custom_components.snopud.statistics.async_add_external_statistics"
        ) as write,
    ):
        assert (await call("verify_statistics"))["discrepancies"] == 1
        write.assert_not_called()
        recorder.async_add_executor_job.return_value = {
            obj.prefix + "_energy": [{"start": 1, "state": 0, "sum": 0}]
        }
        assert (await call("verify_statistics"))["recorder_only_hours"] == 1
        write.assert_not_called()
        obj.publish(await hass.async_add_executor_job(obj.history.rows))
        assert write.call_count == 1


async def startup_check(hass, entry):
    """Keep pending hours until Recorder is running and the audit succeeds."""
    obj = Importer(hass, entry)
    obj.grid_checked = True
    hours = [(1, 2, 3)]
    result = ({"intervals": 4, "failures": 0}, hours, 1800, False)
    with (
        patch.object(obj.history, "sync", return_value=result),
        patch.object(obj.history, "rows", return_value=hours),
        patch.object(obj.history, "acknowledge") as ack,
        patch.object(obj, "audit", new_callable=AsyncMock) as audit,
        patch("custom_components.snopud.check_portal"),
        patch.object(hass, "state", CoreState.starting),
    ):
        await obj.update_locked()
        audit.assert_not_awaited()
        ack.assert_not_called()
        assert obj.update_interval.total_seconds() == 15
        hass.state = CoreState.running
        await obj.update_locked()
        audit.assert_awaited_once_with(hours, hours, full=True)
        ack.assert_called_once()
        assert obj.update_interval.total_seconds() == 1800


async def account_form(hass):
    flow = SnoFlow()
    flow.hass = hass
    flow.client = SimpleNamespace(listed={"12345", "67890"})
    flow.choices = {"opaque": "12345678"}
    flow.found = {"12345678": {"12345"}}
    with patch.object(flow, "_async_current_entries", return_value=[]):
        result = await flow.async_step_account()
    assert result["description_placeholders"]["unlinked"] == "1"
    assert result["data_schema"]({})["account"] == "opaque"
    assert "12345678" not in str(result["data_schema"])
    flow.choices["second"] = "98765432"
    flow.found["98765432"] = {"67890"}
    with patch.object(flow, "_async_current_entries", return_value=[]):
        retry = await flow.async_step_account(
            {"account": "second", "name": "Home", "start": "2999-01-01"}
        )
    assert retry["errors"]
    assert retry["data_schema"]({})["account"] == "second"


def migration_check():
    def update(entry, **changes):
        vars(entry).update(changes)

    entry = SimpleNamespace(data={"meter": "123", "account": "456"}, unique_id="old")
    peers = [entry]
    hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            async_entries=lambda domain: peers, async_update_entry=update
        )
    )
    update_scope(hass, entry)
    assert entry.data["scope"] == "account" and entry.data["meter"] == "123"
    first = entry.unique_id
    update_scope(hass, entry)
    assert entry.unique_id == first
    peers[:] = [
        SimpleNamespace(data={"account": "456", "meter": n}) for n in ("1", "2")
    ]
    for obj in peers:
        update_scope(hass, obj)
    assert all(obj.data["scope"] == "meter" for obj in peers)
    assert peers[0].unique_id != peers[1].unique_id


async def panel_check(hass):
    """Register the real HA panel and verify the command's admin boundary."""
    assert hass.data[DATA_PANELS]["snopud-explorer"].require_admin
    hass.http.async_register_static_paths.assert_awaited_once()
    handler, schema = hass.data["websocket_api"]["snopud/explore"]
    msg = schema({"id": 98, "type": "snopud/explore"})
    conn = Mock(user=SimpleNamespace(is_admin=False))
    try:
        handler(hass, conn, msg)
    except Unauthorized:
        pass
    else:
        raise AssertionError("Non-admin access")
    conn.user.is_admin = True
    handler(hass, conn, msg)
    await hass.async_block_till_done()
    conn.send_result.assert_called_once()
    assert conn.send_result.call_args.args[1]["entries"][0]["account"] == "••••"


def device_link_check(hass, entry):
    """Prefer the entry-scoped lookup and keep older Core releases working."""
    with patch("custom_components.snopud.device.dr.async_get") as get:
        registry = get.return_value
        identifier = ("snopud", entry.entry_id)
        sync_link(hass, entry)
        registry.async_get_device_by_identifier.assert_called_once_with(
            identifier, config_entry_id=entry.entry_id
        )
        registry.async_get_device.assert_not_called()
        registry.async_update_device.assert_called_once()
        registry.async_get_device_by_identifier = None
        sync_link(hass, entry)
        registry.async_get_device.assert_called_once_with(identifiers={identifier})


async def main():
    migration_check()
    with tempfile.TemporaryDirectory() as tmp:
        hass = HomeAssistant(tmp)
        loader.async_setup(hass)
        await issue_registry.async_load(hass)
        entry = fake_entry()
        hass.config_entries = SimpleNamespace(async_entries=lambda domain: [entry])
        hass.http = AsyncMock()
        await async_setup(hass, {})
        await panel_check(hass)
        device_link_check(hass, entry)
        path = Path(__file__).parents[1] / "custom_components/snopud/services.yaml"
        assert set(_SERVICES_SCHEMA(yaml.safe_load(path.read_text()))) == set(ACTIONS)
        assert isinstance(SnoFlow.async_get_options_flow(entry), options.MeterOptions)
        assert options.schema(entry)({})["review_days"] == 30
        obj = Importer(hass, entry)
        entry.runtime_data = obj
        entities = []
        for platform in (sensor, binary_sensor, button):
            await platform.async_setup_entry(hass, entry, entities.extend)
        assert len({e.unique_id for e in entities}) == len(entities) == 29
        assert {entity.device_info["configuration_url"] for entity in entities} == {
            f"homeassistant://navigate/snopud-explorer?entry={entry.entry_id}"
        }
        obj.health["inventory"] = [{"meter": "••••4321"}, {"meter": "••••0002"}]
        ids = {
            e.key: e.native_value
            for e in entities
            if isinstance(e, sensor.MeterSensor)
            and e.key in ("account_id", "meter_ids")
        }
        assert ids == {"account_id": "••••", "meter_ids": "••••4321, ••••0002"}
        for state in (True, False):
            issues.issue(hass, entry, "meter", state)
        await startup_check(hass, entry)
        await account_form(hass)
        await actions(hass, obj)
        await grid_check(obj)
        await hass.async_stop(force=True)


if __name__ == "__main__":
    asyncio.run(main())
