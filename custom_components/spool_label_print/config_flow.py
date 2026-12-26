"""Config flow and settings for Spool Label Print."""
from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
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
    CONF_PRINTER_ENTITIES,
    CONF_PRINTER_ENTITY,
    DOMAIN,
)


def _printer_entities(hass):
    """Return image entities supplied by hass-niimbot."""
    registry = er.async_get(hass)
    return sorted(
        entity_id
        for entity_id, entry in registry.entities.items()
        if entry.platform == "niimbot" and entity_id.startswith("image.")
    )


def _printer_selector(hass):
    """Build a multi-select containing configured NIIMBOT image entities."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                {"value": entity_id, "label": entity_id}
                for entity_id in _printer_entities(hass)
            ],
            multiple=True,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _default_printer_selector(hass):
    """Build a single-select containing configured NIIMBOT image entities."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                {"value": entity_id, "label": entity_id}
                for entity_id in _printer_entities(hass)
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


class SpoolLabelPrintConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the two-step integration setup."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Validate BamBuddy before asking for printers."""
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
                    self._server_data = {
                        CONF_BASE_URL: base_url,
                        CONF_API_KEY: api_key,
                    }
                    return await self.async_step_printers()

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

    async def async_step_printers(self, user_input=None):
        """Require at least one existing NIIMBOT printer before setup completes."""
        entities = _printer_entities(self.hass)
        errors = {}
        if user_input is not None:
            selected = user_input.get(CONF_PRINTER_ENTITIES, [])
            default_printer = user_input.get(CONF_PRINTER_ENTITY)
            if not selected:
                errors["base"] = "no_printer"
            elif default_printer not in selected:
                errors["base"] = "invalid_default_printer"
            else:
                return self.async_create_entry(
                    title=f"BamBuddy ({self._server_data[CONF_BASE_URL].split('://', 1)[-1]})",
                    data={
                        **self._server_data,
                        CONF_PRINTER_ENTITIES: selected,
                        CONF_PRINTER_ENTITY: default_printer,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_PRINTER_ENTITIES, default=[]): _printer_selector(
                    self.hass
                ),
                vol.Required(CONF_PRINTER_ENTITY): _default_printer_selector(
                    self.hass
                )
            }
        )
        return self.async_show_form(
            step_id="printers", data_schema=schema, errors=errors,
            description_placeholders={"printer_count": str(len(entities))},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Create the settings flow."""
        return SpoolLabelPrintOptionsFlow()


class SpoolLabelPrintOptionsFlow(config_entries.OptionsFlow):
    """Manage BamBuddy connection and NIIMBOT printers."""

    async def async_step_init(self, user_input=None):
        """Show the settings menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["server", "printers"],
        )

    async def async_step_server(self, user_input=None):
        """Edit and validate the BamBuddy server connection."""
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
                    self.hass.config_entries.async_update_entry(
                        self.config_entry,
                        data={
                            **self.config_entry.data,
                            CONF_BASE_URL: base_url,
                            CONF_API_KEY: api_key,
                        },
                        title=f"BamBuddy ({base_url.split('://', 1)[-1]})",
                    )
                    await self.hass.config_entries.async_reload(
                        self.config_entry.entry_id
                    )
                    return self.async_create_entry(
                        title="", data=dict(self.config_entry.options)
                    )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_BASE_URL,
                    default=self.config_entry.data[CONF_BASE_URL],
                ): str,
                vol.Optional(
                    CONF_API_KEY,
                    default=self.config_entry.data.get(CONF_API_KEY, ""),
                ): str,
            }
        )
        return self.async_show_form(
            step_id="server", data_schema=schema, errors=errors
        )

    async def async_step_printers(self, user_input=None):
        """Add, remove or change the allowed NIIMBOT printers."""
        current = self.config_entry.options.get(
            CONF_PRINTER_ENTITIES,
            self.config_entry.data.get(
                CONF_PRINTER_ENTITIES,
                [self.config_entry.data.get(CONF_PRINTER_ENTITY)]
                if self.config_entry.data.get(CONF_PRINTER_ENTITY) else [],
            ),
        )
        default_printer = self.config_entry.options.get(
            CONF_PRINTER_ENTITY,
            self.config_entry.data.get(CONF_PRINTER_ENTITY),
        )
        if default_printer not in current and current:
            default_printer = current[0]

        if user_input is not None:
            selected = user_input.get(CONF_PRINTER_ENTITIES, [])
            default_printer = user_input.get(CONF_PRINTER_ENTITY)
            if not selected:
                errors = {"base": "no_printer"}
            elif default_printer not in selected:
                errors = {"base": "invalid_default_printer"}
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_PRINTER_ENTITIES: selected,
                        CONF_PRINTER_ENTITY: default_printer,
                    },
                )
        else:
            errors = {}

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_PRINTER_ENTITIES, default=current
                ): _printer_selector(self.hass),
                vol.Required(
                    CONF_PRINTER_ENTITY,
                    default=default_printer or (current[0] if current else ""),
                ): _default_printer_selector(self.hass),
            }
        )
        return self.async_show_form(
            step_id="printers", data_schema=schema, errors=errors
        )
