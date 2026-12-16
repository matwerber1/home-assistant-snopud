"""Freshness is unknown until two weeks of reporting lag have been sampled."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    sensors = [
        Flag(entry, "limited", "Rate limited"),
        Flag(entry, "queued", "Reimport pending"),
    ]
    if entry.options.get("stale_mode") != "disabled":
        sensors.append(Flag(entry, "stale", "Data stale"))
    async_add_entities(sensors)


class Flag(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Data stale"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, key, name):
        self.key = key
        self._attr_name = name
        if key == "queued":
            self._attr_device_class = None
        super().__init__(entry.runtime_data)
        self._attr_unique_id = entry.entry_id + "_" + key
        self._attr_device_info = DeviceInfo(identifiers={("snopud", entry.entry_id)})

    @property
    def is_on(self):
        return self.coordinator.health.get(self.key)

    @property
    def available(self):
        return self.key != "stale" or super().available
