"""Latest utility readings and synchronization diagnostics."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .explorer import masked

SENSORS = {
    "account_id": ("Account ID", None, None),
    "meter_ids": ("Meter IDs", None, None),
    "energy": ("Latest interval energy", "energy", "kWh"),
    "cost": ("Latest interval cost", "monetary", "USD"),
    "power": ("Latest interval average power", "power", "W"),
    "today_energy": ("Energy today", "energy", "kWh"),
    "today_cost": ("Cost today", "monetary", "USD"),
    "reading": ("Last interval end", "timestamp", None),
    "sync": ("Last successful sync", "timestamp", None),
    "delay": ("Reporting delay", "duration", "min"),
    "missing": ("Missing intervals", None, "intervals"),
    "status": ("Sync status", None, None),
}


EXTRA = {
    "meter_count": ("Observed meters", None, None),
    "scheduled": ("Next eligible sync", "timestamp", None),
    "progress": ("Import progress", None, "%"),
    "oldest": ("History available since", "timestamp", None),
    "estimated": ("Estimated readings", None, "intervals"),
    "persistent_gaps": ("Persistent missing intervals", None, "intervals"),
    "completeness": ("Data completeness", None, "%"),
    "threshold_minutes": ("Stale threshold", "duration", "min"),
    "failures": ("Consecutive failures", None, None),
    "verified": ("Last statistics verification", "timestamp", None),
    "discrepancies": ("Statistics discrepancies", None, "hours"),
}
SENSORS.update(EXTRA)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        MeterSensor(entry, key)
        for key in SENSORS
        if (entry.runtime_data.history.cost or key not in ("cost", "today_cost"))
        and (key != "meter_count" or entry.runtime_data.history.account_mode)
    )


class MeterSensor(CoordinatorEntity, SensorEntity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry, key):
        super().__init__(entry.runtime_data)
        self.key = key
        self._attr_unique_id = entry.entry_id + "_" + key
        (
            self._attr_name,
            self._attr_device_class,
            self._attr_native_unit_of_measurement,
        ) = SENSORS[key]
        self._attr_device_info = DeviceInfo(
            identifiers={("snopud", entry.entry_id)},
            name=entry.title,
            configuration_url="homeassistant://navigate/snopud-explorer?entry="
            + entry.entry_id
            if entry.options.get("explorer", True)
            else None,
            manufacturer="Snohomish County PUD",
            model="Electric account"
            if self.coordinator.history.account_mode
            else "Electric meter",
        )
        if key in EXTRA:
            self._attr_entity_registry_enabled_default = key in (
                "meter_count",
                "scheduled",
                "progress",
                "persistent_gaps",
                "discrepancies",
            )
        if key in EXTRA or key in (
            "account_id",
            "meter_ids",
            "reading",
            "sync",
            "delay",
            "status",
            "missing",
        ):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        entry = self.coordinator.entry
        if self.key == "account_id":
            return masked(entry.data["account"])
        if self.key == "meter_ids":
            if not self.coordinator.history.account_mode:
                return masked(entry.data["meter"])
            ids = [
                item["meter"] for item in self.coordinator.health.get("inventory", [])
            ]
            return (
                ", ".join(ids[:12]) + (" …" if len(ids) > 12 else "") if ids else None
            )
        return self.coordinator.health.get(self.key)

    @property
    def available(self):
        return (
            self.key in EXTRA
            or self.key
            in ("status", "sync", "reading", "missing", "account_id", "meter_ids")
            or super().available
        )

    @property
    def extra_state_attributes(self):
        data = self.coordinator.health
        if (
            self.key in ("meter_count", "meter_ids")
            and self.coordinator.history.account_mode
        ):
            return {
                key: data.get(key)
                for key in ("inventory", "duplicate_days", "held_channels")
            }
        if self.key == "missing":
            return {k: data.get(k) for k in ("persistent_gaps", "estimated")}
        if self.key == "status":
            return {
                "consecutive_failures": data.get("failures", 0),
                "reimport_queued": data.get("queued", False),
            }
        return None
