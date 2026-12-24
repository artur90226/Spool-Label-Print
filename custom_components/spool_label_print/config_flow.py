"""Config flow for Spool Label Print."""

from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BamBuddyApiError, BamBuddyClient
from .const import DOMAIN


class SpoolLabelPrintConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            base_url = user_input[CONF_URL].rstrip("/")
            api_key = user_input[CONF_API_KEY]
            client = BamBuddyClient(
                base_url, api_key, async_get_clientsession(self.hass)
            )
            try:
                await client.get_spools()
            except BamBuddyApiError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(base_url.lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="Spool Label Print",
                    data={"base_url": base_url, "api_key": api_key},
                )

        schema = vol.Schema({
            vol.Required(CONF_URL, default="http://homeassistant.local:8000"): str,
            vol.Required(CONF_API_KEY): str,
        })
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )
