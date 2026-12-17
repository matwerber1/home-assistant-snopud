"""Per-meter preferences. Login and identity remain in the config entry."""

import voluptuous as vol
from homeassistant.config_entries import OptionsFlowWithReload
from homeassistant.helpers import selector


def schema(entry):
    values = entry.options
    fields = {}

    def add(key, default, validator):
        fields[vol.Required(key, default=values.get(key, default))] = validator

    add("name", entry.title, vol.All(str, vol.Length(min=1, max=64)))
    add("add_to_energy", entry.data.get("add_to_energy", False), bool)
    add("import_cost", True, bool)
    add("missing_cost", "energy", vol.In(["energy", "skip"]))
    add("include_estimates", True, bool)
    add("review_days", 30, number(7, 90))
    add("stale_mode", "automatic", vol.In(["automatic", "custom", "disabled"]))
    add("stale_hours", 24, number(1, 168))
    add("gap_hours", 48, number(12, 168))
    add("explorer", True, bool)
    add("auto_recover", True, bool)
    return vol.Schema(fields)


def number(low, high):
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low, max=high, step=1, mode=selector.NumberSelectorMode.BOX
        )
    )


class MeterOptions(OptionsFlowWithReload):
    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        errors = {}
        if user_input is not None:
            values = dict(user_input)
            name = values.pop("name").strip()
            if not name:
                errors["name"] = "blank_name"
            elif any(
                e.title.casefold() == name.casefold() and e.entry_id != entry.entry_id
                for e in self.hass.config_entries.async_entries("snopud")
            ):
                errors["name"] = "duplicate_name"
            else:
                for key in ("review_days", "stale_hours", "gap_hours"):
                    values[key] = int(values[key])
                if name != entry.title:
                    self.hass.config_entries.async_update_entry(entry, title=name)
                return self.async_create_entry(title="", data=values)
        return self.async_show_form(
            step_id="init", data_schema=schema(entry), errors=errors
        )
