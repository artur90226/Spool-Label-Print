"""Config flow and options for Spool Label Print."""
from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    BamBuddyApiError,
    BamBuddyAuthError,
    BamBuddyClient,
    validate_base_url,
)
from .const import (
    CONF_API_KEY,
    CONF_BASE_URL,
    CONF_PRINTER_ENTITY,
    DOMAIN,
)


class SpoolLabelPrintConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the integration setup."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Set up BamBuddy."""
        errors = {}
        if user_input is not None:
            try:
                base_url = validate_base_url(user_input[CONF_BASE_URL])
            except ValueError:
                errors["base"] = "invalid_url"
            else:
                api_key = user_input.get(CONF_API_KEY, "").strip()
                client = BamBuddyClient(
                    base_url, api_key, async_get_clientsession(self.hass)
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
                    CONF_BASE_URL, default="http://example.invalid:8000"
                ): str,
                vol.Optional(CONF_API_KEY, default=""): str,
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Create the options flow."""
        return SpoolLabelPrintOptionsFlow()


class SpoolLabelPrintOptionsFlow(config_entries.OptionsFlow):
    """Handle optional integration settings."""

    async def async_step_init(self, user_input=None):
        """Select the default NIIMBOT printer."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        entities = sorted(
            state.entity_id for state in self.hass.states.async_all("image")
        )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_PRINTER_ENTITY,
                    default=self.config_entry.options.get(
                        CONF_PRINTER_ENTITY, ""
                    ),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            {"value": entity_id, "label": entity_id}
                            for entity_id in entities
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
