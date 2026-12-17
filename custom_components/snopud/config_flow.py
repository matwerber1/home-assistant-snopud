"""Authenticate first, then select an account confirmed by the electric export."""

import asyncio
from datetime import datetime, timedelta
from time import monotonic

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .intervals import PACIFIC
from .meters import meter_key
from .options import MeterOptions
from .portal import AuthenticationRequired, Portal, RateLimited, RequestGate

GUIDE_URL = "https://www.snopud.com/account/my-account/mysnopud-info/mysnopud-granting-secondary-access/"


def login_fields(email):
    return {
        vol.Required("email", default=email): str,
        vol.Required("password"): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
    }


class SnoFlow(config_entries.ConfigFlow, domain="snopud"):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return MeterOptions()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input:
            problem = await self.validate(user_input, discover=True)
            if problem:
                errors["base"] = problem
            else:
                return await self.async_step_account()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(login_fields((user_input or {}).get("email", ""))),
            errors=errors,
            description_placeholders={"guide_url": GUIDE_URL},
        )

    async def validate(self, values, discover=False):
        """Keep the authenticated session inside this flow until selection."""
        cache = self.hass.data.setdefault("snopud", {})
        async with cache.setdefault("portal_lock", asyncio.Lock()):
            if monotonic() < cache.get("after", 0):
                return "cooldown"
            client = Portal(values, cache.setdefault("gate", RequestGate()))
            cache["after"] = monotonic() + 60
            try:
                job = (
                    client.verify_account
                    if values.get("scope") == "account"
                    else client.connect
                )
                found = await self.hass.async_add_executor_job(
                    client.discover if discover else job
                )
            except AuthenticationRequired:
                return "invalid_auth"
            except RateLimited as exc:
                cache["after"] = monotonic() + max(3600, exc.args[0])
                return "cooldown"
            except Exception:  # noqa: BLE001 - keep portal details private
                return "cannot_connect"
            if discover:
                if not found:
                    return "no_accounts"
                self.client = client
                self.choices = {meter_key({"account": a}): a for a in sorted(found)}
                self.found = found
            else:
                cache.setdefault("validated", {})[meter_key(values)] = client
            return None

    async def async_step_account(self, user_input=None):
        today = datetime.now(PACIFIC).date()
        configured = {e.data["account"] for e in self._async_current_entries()}
        choices = {
            key: f"{i}. ••••{a[-4:]} ({len(self.found[a])})"
            for i, (key, a) in enumerate(self.choices.items(), 1)
            if a not in configured
        }
        if not choices:
            return self.async_abort(reason="already_configured")
        errors = {}
        if user_input:
            if user_input.get("account") not in choices:
                return self.async_abort(reason="already_configured")
            errors = self.errors(user_input, today)
            if not errors:
                return await self.create_account(user_input)
        return self.account_form(choices, user_input or {}, today, errors)

    def account_form(self, choices, values, today, errors):
        field = (
            vol.Required("account", default=next(iter(choices)))
            if len(choices) == 1
            else vol.Required("account", default=values.get("account", vol.UNDEFINED))
        )
        fields = {
            field: selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[{"value": k, "label": v} for k, v in choices.items()],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required("name", default=values.get("name", "SnoPUD")): vol.All(
                str, vol.Length(min=1, max=64)
            ),
            vol.Required(
                "start",
                default=values.get("start", (today - timedelta(days=29)).isoformat()),
            ): selector.DateSelector(),
        }
        for key in ("add_to_energy", "import_cost", "include_estimates"):
            fields[
                vol.Required(key, default=values.get(key, key != "add_to_energy"))
            ] = bool
        return self.async_show_form(
            step_id="account",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={
                "unlinked": str(
                    len(self.client.listed - set().union(*self.found.values()))
                )
            },
        )

    def errors(self, values, today):
        name = values["name"].strip()
        if not name:
            return {"name": "blank_name"}
        if any(
            e.title.casefold() == name.casefold() for e in self._async_current_entries()
        ):
            return {"name": "duplicate_name"}
        if values["start"] > today.isoformat():
            return {"start": "future"}
        return {}

    async def create_account(self, values):
        key = values["account"]
        await self.async_set_unique_id(key)
        self._abort_if_unique_id_configured()
        account = self.choices[key]
        if any(e.data["account"] == account for e in self._async_current_entries()):
            return self.async_abort(reason="already_configured")
        client = self.client
        data = {
            **client.credentials,
            "scope": "account",
            "account": account,
            "start": values["start"],
            "add_to_energy": values["add_to_energy"],
        }
        client.credentials = data
        client.account = account
        self.hass.data["snopud"].setdefault("validated", {})[key] = client
        return self.async_create_entry(
            title=values["name"].strip(),
            data=data,
            options={k: values[k] for k in ("import_cost", "include_estimates")},
        )

    async def async_step_reconfigure(self, user_input=None):
        return await self.configure(user_input, self._get_reconfigure_entry())

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self.configure(user_input, self._get_reauth_entry(), True)

    async def configure(self, values, entry, reauth=False):
        defaults = entry.data
        errors = {}
        if values:
            if (
                values.get("start", defaults["start"])
                > datetime.now(PACIFIC).date().isoformat()
            ):
                errors["start"] = "future"
            else:
                updates = {
                    key: values[key]
                    for key in ("email", "password", "start")
                    if key in values
                }
                updates["generation"] = defaults.get("generation", 0) + 1
                problem = await self.validate({**defaults, **updates})
                if not problem:
                    return self.async_update_reload_and_abort(
                        entry,
                        data_updates=updates,
                        reason="reauth_successful"
                        if reauth
                        else "reconfigure_successful",
                    )
                errors["base"] = problem
        fields = login_fields((values or {}).get("email", defaults.get("email", "")))
        if not reauth:
            fields[
                vol.Required(
                    "start", default=(values or {}).get("start", defaults["start"])
                )
            ] = selector.DateSelector()
        return self.async_show_form(
            step_id="reauth_confirm" if reauth else "reconfigure",
            data_schema=vol.Schema(fields),
            errors=errors,
            description_placeholders={"guide_url": GUIDE_URL},
        )
