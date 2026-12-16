"""Allowlisted diagnostics, excluding account, device and credential details."""


async def async_get_config_entry_diagnostics(hass, entry):
    obj = entry.runtime_data
    return {
        "health": {
            k: obj.health[k]
            for k in (
                "status",
                "failures",
                "next",
                "samples",
                "threshold_minutes",
                "intervals",
                "estimated",
                "missing",
                "delay",
                "queued",
                "meter_count",
                "duplicate_days",
                "held_channels",
                "progress",
                "limited",
                "persistent_gaps",
                "completeness",
                "discrepancies",
                "stale",
            )
            if k in obj.health
        },
        "repaired_hours_since_start": obj.repaired,
        "last_full_check": obj.checked.isoformat() if obj.checked else None,
    }
