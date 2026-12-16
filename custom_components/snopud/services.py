"""Meter-specific admin actions and read-only service responses."""

import sqlite3
from datetime import datetime, time

import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.update_coordinator import UpdateFailed

from .archive import local_action, summarize
from .intervals import PACIFIC
from .issues import issue
from .meters import select_entry

DOMAIN = "snopud"
ACTIONS = (
    "sync",
    "check_gaps",
    "recover_gaps",
    "cancel_reimport",
    "reimport",
    "verify_statistics",
    "rebuild_statistics",
    "get_usage",
)


def register(hass):
    """Register once. Reject ambiguous meter targets before doing work."""

    async def handle(call):
        try:
            entry = select_entry(
                hass.config_entries.async_entries(DOMAIN),
                call.data.get("config_entry_id"),
            )
        except ValueError as exc:
            raise ServiceValidationError(str(exc)) from None
        result = await execute(entry.runtime_data, call.service, call.data)
        return result if call.return_response else None

    for action in ACTIONS:
        fields = {vol.Optional("config_entry_id"): cv.string}
        if action in ("get_usage", "reimport"):
            fields.update(
                {vol.Required("start_date"): cv.date, vol.Required("end_date"): cv.date}
            )
        elif action == "rebuild_statistics":
            fields[vol.Optional("start_date")] = cv.date
        mode = SupportsResponse.NONE
        if action == "get_usage":
            mode = SupportsResponse.ONLY
        elif action in ("verify_statistics", "check_gaps"):
            mode = SupportsResponse.OPTIONAL
        async_register_admin_service(
            hass,
            DOMAIN,
            action,
            handle,
            schema=vol.Schema(fields),
            supports_response=mode,
        )


async def execute(obj, action, data):
    """Serialize actions with the selected meter's coordinator."""
    try:
        return await run_action(obj, action, data)
    except UpdateFailed as exc:
        raise ServiceValidationError(str(exc)) from None
    except sqlite3.Error:
        issue(obj.hass, obj.entry, "database", True)
        raise ServiceValidationError("Local archive unavailable.") from None


async def run_action(obj, action, data):
    today = datetime.now(PACIFIC).date()
    start = data.get("start_date", obj.history.first)
    end = data.get("end_date", today)
    if not start <= end <= today:
        raise ServiceValidationError("Choose an ordered date range ending by today.")
    job = obj.hass.async_add_executor_job
    async with obj.lock:
        if action == "get_usage":
            return await job(summarize, obj.history.path, start, end, obj.history.cost)
        if action in ("rebuild_statistics", "verify_statistics"):
            since = (
                datetime.combine(start, time.min, PACIFIC).timestamp()
                if "start_date" in data
                else 0
            )
            rows = await job(obj.history.rows, since)
            if action == "verify_statistics":
                return await obj.verify(rows)
            await obj.audit(rows, full=not since)
            return None
        try:
            if action == "reimport":
                if start < obj.history.first:
                    raise ServiceValidationError("Use Reconfigure to extend history.")
                await job(obj.history.queue, start, end)
            report = await job(local_action, obj.history, action)
        except ValueError:
            raise ServiceValidationError(
                "Check for queued work or sign in again."
            ) from None
        if action == "sync" and obj.history.account_mode:
            obj.history.portal.catalog_date = None
        obj.health.update(report)
        obj.async_update_listeners()
    if action == "sync":
        await obj.async_request_refresh()
    if action == "check_gaps":
        return {
            key: report.get(key, 0)
            for key in ("missing", "persistent_gaps", "estimated", "intervals")
        }
    return None
