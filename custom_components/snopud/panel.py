"""Admin-only local SnoPUD panel and archive queries."""

import sqlite3
from datetime import datetime
from pathlib import Path

import voluptuous as vol
from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState

from .explorer import masked, report
from .intervals import PACIFIC

PATH = "snopud-explorer"


async def register_panel(hass):
    """Serve only the bundled frontend. Data requires an admin websocket."""
    root = Path(__file__).parent / "www"
    await hass.http.async_register_static_paths(
        [StaticPathConfig("/snopud-assets", str(root), False)]
    )
    websocket_api.async_register_command(hass, explore)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PATH,
        webcomponent_name=PATH,
        sidebar_title="SnoPUD Explorer",
        sidebar_icon="mdi:chart-timeline-variant",
        module_url="/snopud-assets/explorer.js",
        embed_iframe=False,
        require_admin=True,
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "snopud/explore",
        vol.Optional("entry"): str,
        vol.Optional("source"): str,
        vol.Optional("start"): str,
        vol.Optional("end"): str,
        vol.Optional("unit"): vol.In(["interval", "hour", "day", "month"]),
        vol.Optional("compare"): bool,
        vol.Optional("reveal"): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def explore(hass, connection, msg):
    """List loaded accounts or read one selected local database."""
    entries = {
        e.entry_id: e
        for e in hass.config_entries.async_entries("snopud")
        if e.state is ConfigEntryState.LOADED and e.options.get("explorer", True)
    }
    if "entry" not in msg:
        connection.send_result(
            msg["id"],
            {
                "today": datetime.now(PACIFIC).date().isoformat(),
                "entries": [
                    {
                        "id": key,
                        "name": entry.title,
                        "account": masked(entry.data["account"]),
                    }
                    for key, entry in entries.items()
                ],
            },
        )
        return
    try:
        history = entries[msg["entry"]].runtime_data.history
        result = await hass.async_add_executor_job(report, history, msg)
    except (KeyError, ValueError, OverflowError, sqlite3.Error, OSError):
        connection.send_error(
            msg["id"],
            "unavailable",
            "Check the selected account and dates (1–366 days).",
        )
        return
    connection.send_result(msg["id"], result)
