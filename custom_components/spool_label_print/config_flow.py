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
    CONF_PRINTER_CONNECTION_ENTITY,
    CONF_PRINTER_ENTITIES,
    CONF_PRINTER_ENTITY,
    CONF_PRINTER_IMAGE_ENTITY,
    CONF_PREVIEW_ACTION,
    CONF_PRINT_ACTION,
    DOMAIN,
)


def _niimbot_entities(hass, domain):
    """Return NIIMBOT entities for a domain."""
    registry = er.async_get(hass)
    return sorted(
        entity_id
        for entity_id, entry in registry.entities.items()
        if entry.platform == "niimbot" and entity_id.startswith(f"{domain}.")
    )


def _entity_selector(hass, domain, optional=False):
    """Build a selector containing NIIMBOT entities for a domain."""
    options = [
        {"value": entity_id, "label": entity_id}
        for entity_id in _niimbot_entities(hass, domain)
    ]
    if optional:
        options.insert(0, {"value": "", "label": "Keine Auswahl"})
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _suggested_entity(hass, printer_entity, domain, suffixes):
    """Suggest a matching entity belonging to the selected printer device."""
    registry = er.async_get(hass)
    printer = registry.async_get(printer_entity) if printer_entity else None
    if not printer or not printer.device_id:
        return ""
    entities = sorted(
        entity.entity_id
        for entity in registry.entities.values()
        if entity.device_id == printer.device_id
        and entity.platform == "niimbot"
        and entity.entity_id.startswith(f"{domain}.")
    )
    return next(
        (entity_id for suffix in suffixes for entity_id in entities if entity_id.endswith(suffix)),
        entities[0] if entities else "",
    )


def _printer_schema(hass, defaults=None):
    """Build the complete printer configuration on one form."""
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_PRINTER_ENTITY,
                default=defaults.get(CONF_PRINTER_ENTITY) or None,
            ): _entity_selector(hass, "image"),
            vol.Required(
                CONF_PRINTER_CONNECTION_ENTITY,
                default=defaults.get(CONF_PRINTER_CONNECTION_ENTITY) or None,
            ): _entity_selector(hass, "binary_sensor"),
            vol.Optional(
                CONF_PRINTER_IMAGE_ENTITY,
                default=defaults.get(CONF_PRINTER_IMAGE_ENTITY, ""),
            ): _entity_selector(hass, "image", optional=True),
            vol.Optional(
                CONF_PREVIEW_ACTION,
                default=defaults.get(CONF_PREVIEW_ACTION, []),
            ): selector.ActionSelector(),
            vol.Optional(
                CONF_PRINT_ACTION,
                default=defaults.get(CONF_PRINT_ACTION, []),
            ): selector.ActionSelector(),
        }
    )


class SpoolLabelPrintConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle integration setup."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Validate BamBuddy, then configure all NIIMBOT entities together."""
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
        """Select printer, connection status and last-label image on one form."""
        errors = {}
        if user_input is not None:
            printer = user_input.get(CONF_PRINTER_ENTITY)
            connection = user_input.get(CONF_PRINTER_CONNECTION_ENTITY)
            image = user_input.get(CONF_PRINTER_IMAGE_ENTITY, "")
            if not printer:
                errors["base"] = "no_printer"
            elif not connection:
                errors["base"] = "no_connection_entity"
            else:
                return self.async_create_entry(
                    title=f"BamBuddy ({self._server_data[CONF_BASE_URL].split('://', 1)[-1]})",
                    data={
                        **self._server_data,
                        CONF_PRINTER_ENTITY: printer,
                        CONF_PRINTER_ENTITIES: [printer],
                        CONF_PRINTER_CONNECTION_ENTITY: connection,
                        CONF_PRINTER_IMAGE_ENTITY: image,
                        CONF_PREVIEW_ACTION: user_input.get(CONF_PREVIEW_ACTION, []),
                        CONF_PRINT_ACTION: user_input.get(CONF_PRINT_ACTION, []),
                    },
                )

        defaults = {}
        if _niimbot_entities(self.hass, "image"):
            printer = _niimbot_entities(self.hass, "image")[0]
            defaults[CONF_PRINTER_ENTITY] = printer
            defaults[CONF_PRINTER_CONNECTION_ENTITY] = _suggested_entity(
                self.hass, printer, "binary_sensor",
                ("_connection", "_konnektivitat"),
            )
            defaults[CONF_PRINTER_IMAGE_ENTITY] = _suggested_entity(
                self.hass, printer, "image", ("_last_label_made",)
            )
        return self.async_show_form(
            step_id="printers",
            data_schema=_printer_schema(self.hass, defaults),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Create the settings flow."""
        return SpoolLabelPrintOptionsFlow()


class SpoolLabelPrintOptionsFlow(config_entries.OptionsFlow):
    """Manage BamBuddy connection and NIIMBOT entities."""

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
        """Configure all NIIMBOT entities together."""
        current = {
            CONF_PRINTER_ENTITY: self.config_entry.options.get(
                CONF_PRINTER_ENTITY,
                self.config_entry.data.get(CONF_PRINTER_ENTITY, ""),
            ),
            CONF_PRINTER_CONNECTION_ENTITY: self.config_entry.options.get(
                CONF_PRINTER_CONNECTION_ENTITY,
                self.config_entry.data.get(CONF_PRINTER_CONNECTION_ENTITY, ""),
            ),
            CONF_PRINTER_IMAGE_ENTITY: self.config_entry.options.get(
                CONF_PRINTER_IMAGE_ENTITY,
                self.config_entry.data.get(CONF_PRINTER_IMAGE_ENTITY, ""),
            ),
            CONF_PREVIEW_ACTION: self.config_entry.options.get(
                CONF_PREVIEW_ACTION,
                self.config_entry.data.get(CONF_PREVIEW_ACTION, []),
            ),
            CONF_PRINT_ACTION: self.config_entry.options.get(
                CONF_PRINT_ACTION,
                self.config_entry.data.get(CONF_PRINT_ACTION, []),
            ),
        }
        errors = {}
        if user_input is not None:
            printer = user_input.get(CONF_PRINTER_ENTITY)
            connection = user_input.get(CONF_PRINTER_CONNECTION_ENTITY)
            image = user_input.get(CONF_PRINTER_IMAGE_ENTITY, "")
            if not printer:
                errors["base"] = "no_printer"
            elif not connection:
                errors["base"] = "no_connection_entity"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_PRINTER_ENTITY: printer,
                        CONF_PRINTER_ENTITIES: [printer],
                        CONF_PRINTER_CONNECTION_ENTITY: connection,
                        CONF_PRINTER_IMAGE_ENTITY: image,
                        CONF_PREVIEW_ACTION: user_input.get(CONF_PREVIEW_ACTION, []),
                        CONF_PRINT_ACTION: user_input.get(CONF_PRINT_ACTION, []),
                    },
                )

        return self.async_show_form(
            step_id="printers",
            data_schema=_printer_schema(self.hass, current),
            errors=errors,
        )
