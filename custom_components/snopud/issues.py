"""Create actionable per-entry Repairs without credentials or response data."""

from homeassistant.helpers import issue_registry as ir

KINDS = ("authentication", "meter", "format", "statistics", "database", "channels")


def issue(hass, entry, kind, active):
    key = f"{entry.entry_id}_{kind}"
    if not active:
        ir.async_delete_issue(hass, "snopud", key)
        return
    ir.async_create_issue(
        hass,
        "snopud",
        key,
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key=kind,
        translation_placeholders={"meter": entry.title},
    )


def check_portal(hass, entry, data, blocked):
    issue(
        hass,
        entry,
        "channels",
        bool(data.get("held_channels") or data.get("duplicate_days")),
    )
    issue(hass, entry, "authentication", blocked)
    if not data["failures"] and not blocked:
        for key in ("meter", "format"):
            issue(hass, entry, key, False)
    elif data["failures"] >= 3:
        reason = data["status"]
        if reason == "Paused: MeterUnavailable":
            issue(hass, entry, "meter", True)
        elif reason in (
            "Paused: ValueError",
            "Paused: InvalidOperation",
            "Paused: JSONDecodeError",
            "Paused: Error",
        ):
            issue(hass, entry, "format", True)
