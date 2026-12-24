"""Config flow for Spool Label Print."""

from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BamBuddyApiError, BamBuddyAuthError, BamBuddyClient, validate_base_url
from .const import CONF_API_KEY, CONF_BASE_URL, DOMAIN


class SpoolLabelPrintConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up a BamBuddy connection."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                base_url = validate_base_url(user_input[CONF_BASE_URL])
            except ValueError:
                errors["base"] = "invalid_url"
            else:
                api_key = user_input.get(CONF_API_KEY, "").strip()
                client = BamBuddyClient(
                    base_url,
                    api_key,
                    async_get_clientsession(self.hass),
                )
                try:
                    await client.get_spools()
                except BamBuddyAuthError:
                    errors["base"] = "invalid_auth"
                except BamBuddyApiError:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(base_url.casefold())
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=f"BamBuddy ({base_url.split('://', 1)[-1]})",
                        data={
                            CONF_BASE_URL: base_url,
                            CONF_API_KEY: api_key,
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_BASE_URL,
                    default="http://example.invalid:8000",
                ): str,
                vol.Optional(CONF_API_KEY, default=""): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )
