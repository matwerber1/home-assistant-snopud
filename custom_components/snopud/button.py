"""Non-destructive maintenance buttons. Changes to queued work require admin actions."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo

from .services import execute


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        MeterButton(entry, key, title)
        for key, title in (
            ("sync", "Sync now"),
            ("check_gaps", "Check for missing readings"),
            ("verify_statistics", "Verify statistics"),
        )
    )


class MeterButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, key, title):
        self.obj = entry.runtime_data
        self.key = key
        self._attr_name = title
        self._attr_unique_id = f"{entry.entry_id}_button_{key}"
        self._attr_device_info = DeviceInfo(identifiers={("snopud", entry.entry_id)})

    async def async_press(self):
        await execute(self.obj, self.key, {})
