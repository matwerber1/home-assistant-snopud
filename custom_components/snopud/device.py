"""Consistent account device metadata across all SnoPUD platforms."""

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo


def explorer_url(entry):
    """Return the account-scoped internal link without utility identifiers."""
    if entry.options.get("explorer", True):
        return f"homeassistant://navigate/snopud-explorer?entry={entry.entry_id}"
    return None


def sync_link(hass, entry):
    """Refresh pre-existing device links after all platforms have registered."""
    registry = dr.async_get(hass)
    identifier = ("snopud", entry.entry_id)
    if lookup := getattr(registry, "async_get_device_by_identifier", None):
        device = lookup(identifier, config_entry_id=entry.entry_id)
    else:
        device = registry.async_get_device(identifiers={identifier})
    url = explorer_url(entry)
    if device and device.configuration_url != url:
        registry.async_update_device(device.id, configuration_url=url)


def device_info(entry):
    """Build identical device information regardless of platform setup order."""
    return DeviceInfo(
        identifiers={("snopud", entry.entry_id)},
        name=entry.title,
        configuration_url=explorer_url(entry),
        manufacturer="Snohomish County PUD",
        model="Electric account"
        if entry.runtime_data.history.account_mode
        else "Electric meter",
    )
