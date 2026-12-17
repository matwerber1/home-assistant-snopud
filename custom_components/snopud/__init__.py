"""SnoPUD quarter-hour electricity importer."""

import asyncio
import logging
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from homeassistant.components.energy import async_get_manager
from homeassistant.components.energy.data import GRID_SOURCE_SCHEMA
from homeassistant.core import CoreState
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.update_coordinator import UpdateFailed

from .device import sync_link
from .history import History
from .intervals import PACIFIC
from .issues import KINDS, check_portal, issue
from .meters import meter_key, should_add_grid
from .panel import register_panel
from .portal import Portal, RequestGate
from .services import register
from .statistics import RecorderCoordinator

_LOGGER = logging.getLogger(__name__)
DOMAIN = "snopud"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass, config):
    await register_panel(hass)
    register(hass)
    return True


def update_scope(hass, entry):
    """Keep existing parallel meter entries isolated, including disabled peers."""
    peers = [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.data.get("account") == entry.data["account"]
    ]
    if not entry.data.get("scope") and len(peers) > 1:
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, "scope": "meter"},
            unique_id=meter_key(entry.data),
        )
    elif len(peers) == 1 and not entry.data.get("scope"):
        data = {**entry.data, "scope": "account"}
        hass.config_entries.async_update_entry(
            entry, data=data, unique_id=meter_key(data)
        )
    elif entry.unique_id == DOMAIN:
        hass.config_entries.async_update_entry(entry, unique_id=meter_key(entry.data))


async def async_setup_entry(hass, entry):
    update_scope(hass, entry)
    importer = Importer(hass, entry)
    entry.runtime_data = importer
    await importer.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(
        entry, ["sensor", "binary_sensor", "button"]
    )
    sync_link(hass, entry)
    return True


async def async_unload_entry(hass, entry):
    async with entry.runtime_data.lock:
        return await hass.config_entries.async_unload_platforms(
            entry, ["sensor", "binary_sensor", "button"]
        )


async def async_remove_entry(hass, entry):
    for kind in KINDS:
        issue(hass, entry, kind, False)


class Importer(RecorderCoordinator):
    def __init__(self, hass, entry):
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(minutes=30),
        )
        self.prefix = f"snopud:{entry.entry_id.lower()}"
        cache = hass.data.setdefault(DOMAIN, {})
        self.portal_lock = cache.setdefault("portal_lock", asyncio.Lock())
        self.grid_lock = cache.setdefault("grid_lock", asyncio.Lock())
        self.entry = entry
        self.add_to_energy = entry.options.get(
            "add_to_energy", entry.data.get("add_to_energy")
        )
        self.title = entry.title
        client = cache.setdefault("validated", {}).pop(meter_key(entry.data), None)
        if client is None or client.credentials != entry.data:
            client = Portal(entry.data, cache.setdefault("gate", RequestGate()))
        self.history = History(
            Path(hass.config.path(f"snopud-{entry.entry_id}.db")),
            client,
            date.fromisoformat(entry.data["start"]),
            entry.options,
        )
        self.grid_checked = False
        self.lock = asyncio.Lock()
        self.checked = None
        self.health = {}
        self.repaired = 0

    async def _async_update_data(self):
        async with self.lock:
            self.update_interval = timedelta(minutes=30)
            try:
                return await self.update_locked()
            except (ConfigEntryAuthFailed, UpdateFailed):
                raise
            except sqlite3.Error:
                issue(self.hass, self.entry, "database", True)
                raise UpdateFailed("Local archive unavailable") from None
            except Exception as exc:  # noqa: BLE001 - report only the category
                self.health["status"] = "Local check failed"
                raise UpdateFailed(type(exc).__name__) from None

    async def update_locked(self):
        async with self.portal_lock:
            data, hours, wait, blocked = await self.hass.async_add_executor_job(
                self.history.sync
            )
        issue(self.hass, self.entry, "database", False)
        check_portal(self.hass, self.entry, data, blocked)
        for key in ("verified", "discrepancies"):
            if key in self.health:
                data[key] = self.health[key]
        self.health = data
        if blocked:
            raise ConfigEntryAuthFailed("Sign in to MySnoPUD again")
        # Recorder processes queued writes only after Core finishes startup.
        # Keep the dirty checkpoint until the first running refresh verifies it.
        if self.hass.state is not CoreState.running:
            self.update_interval = timedelta(seconds=15)
            return data
        today = datetime.now(PACIFIC).date()
        if self.checked != today:
            await self.audit(
                await self.hass.async_add_executor_job(self.history.rows),
                hours,
                full=True,
            )
            if data.get("intervals", 0) >= 4:
                self.checked = today
        elif hours:
            await self.audit(hours, hours)
        if hours:
            await self.hass.async_add_executor_job(self.history.acknowledge)
        if data.get("reading") and not self.grid_checked:
            if self.add_to_energy is not False:
                async with self.grid_lock:
                    await self.grid()
            self.grid_checked = True
        self.update_interval = timedelta(seconds=max(15, min(wait, 1800)))
        if data["failures"]:
            raise UpdateFailed(data["status"])
        return data

    async def grid(self):
        manager = await async_get_manager(self.hass)
        sources = (manager.data or {}).get("energy_sources", [])
        if not should_add_grid(sources, self.prefix, self.add_to_energy):
            return
        flow = {"stat_energy_from": self.prefix + "_energy"}
        if self.history.cost:
            flow["stat_cost"] = self.prefix + "_cost"
        updated = list(sources)
        if "flow_from" in getattr(GRID_SOURCE_SCHEMA, "schema", {}):
            flow.update(entity_energy_price=None, number_energy_price=None)
            flow.setdefault("stat_cost", None)
            prior = next((s for s in sources if s["type"] == "grid"), None)
            grid: dict = prior or {
                "type": "grid",
                "flow_to": [],
                "flow_from": [],
                "cost_adjustment_day": 0,
            }
            source = GRID_SOURCE_SCHEMA(
                {**grid, "flow_from": [*grid["flow_from"], flow]}
            )
            if prior:
                updated[updated.index(prior)] = source
            else:
                updated.append(source)
        else:
            updated.append(GRID_SOURCE_SCHEMA({"type": "grid", **flow}))
        await manager.async_update({"energy_sources": updated})
