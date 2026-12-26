""""Config flow and settings for Spool Label Print."""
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
    """Build a single-select containing configured NIIMBOT printer entities."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                {"value": entity_id, "label": entity_id}
                for entity_id in _printer_entities(hass)
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _related_entities(hass, printer_entity, domain):
    """Find NIIMBOT entities on the selected printer device."""
    registry = er.async_get(hass)
    printer = registry.async_get(printer_entity) if printer_entity else None
    if not printer or not printer.device_id:
        return []
    return sorted(
        entity.entity_id
        for entity in registry.entities.values()
        if entity.device_id == printer.device_id
        and entity.platform == "niimbot"
        and entity.entity_id.startswith(f"{domain}.")
    )


def _related_selector(hass, printer_entity, domain, optional=False):
    """Build a selector limited to entities belonging to the selected printer."""
    entities = _related_entities(hass, printer_entity, domain)
    options = ([{"value": "", "label": "Keine Auswahl"}] if optional else [])
    options.extend({"value": entity_id, "label": entity_id} for entity_id in entities)
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _suggested_entity(hass, printer_entity, domain, suffixes):
    """Suggest a matching entity on the selected NIIMBOT device."""
    entities = _related_entities(hass, printer_entity, domain)
    return next(
        (entity_id for suffix in suffixes for entity_id in entities if entity_id.endswith(suffix)),
        entities[0] if entities else "",
    )


class SpoolLabelPrintConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the two-step integration setup."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Validate BamBuddy before asking for printer entities."""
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
        """Select the NIIMBOT printer before its related entities."""
        if user_input is not None:
            self._selected_printer = user_input.get(CONF_PRINTER_ENTITY)
            if self._selected_printer:
                return await self.async_step_printer_entities()
        schema = vol.Schema(
            {vol.Required(CONF_PRINTER_ENTITY): _printer_selector(self.hass)}
        )
        return self.async_show_form(step_id="printers", data_schema=schema)

    async def async_step_printer_entities(self, user_input=None):
        """Select the connection and last-label image entities."""
        errors = {}
        if user_input is not None:
            connection = user_input.get(CONF_PRINTER_CONNECTION_ENTITY)
            image = user_input.get(CONF_PRINTER_IMAGE_ENTITY, "")
            if not connection:
                errors["base"] = "no_connection_entity"
            else:
                return self.async_create_entry(
                    title=f"BamBuddy ({self._server_data[CONF_BASE_URL].split('://', 1)[-1]})",
                    data={
                        **self._server_data,
                        CONF_PRINTER_ENTITY: self._selected_printer,
                        CONF_PRINTER_ENTITIES: [self._selected_printer],
                        CONF_PRINTER_CONNECTION_ENTITY: connection,
                        CONF_PRINTER_IMAGE_ENTITY: image,
                    },
                )

        suggested_connection = _suggested_entity(
            self.hass, self._selected_printer, "binary_sensor",
            ("_connection", "_konnektivitat")
        )
        suggested_image = _suggested_entity(
            self.hass, self._selected_printer, "image", ("_last_label_made",)
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_PRINTER_CONNECTION_ENTITY, default=suggested_connection
                ): _related_selector(self.hass, self._selected_printer, "binary_sensor"),
                vol.Optional(
                    CONF_PRINTER_IMAGE_ENTITY, default=suggested_image
                ): _related_selector(
                    self.hass, self._selected_printer, "image", optional=True
                ),
            }
        )
        return self.async_show_form(
            step_id="printer_entities", data_schema=schema, errors=errors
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
        """Select the NIIMBOT printer to configure."""
        current = self.config_entry.options.get(
            CONF_PRINTER_ENTITY,
            self.config_entry.data.get(CONF_PRINTER_ENTITY),
        )
        if user_input is not None:
            self._selected_printer = user_input.get(CONF_PRINTER_ENTITY)
            if self._selected_printer:
                return await self.async_step_printer_entities()
        schema = vol.Schema(
            {
                vol.Required(CONF_PRINTER_ENTITY, default=current): _printer_selector(self.hass)
            }
        )
        return self.async_show_form(step_id="printers", data_schema=schema)

    async def async_step_printer_entities(self, user_input=None):
        """Select the connection and last-label image entities."""
        configured_printer = self.config_entry.options.get(
            CONF_PRINTER_ENTITY, self.config_entry.data.get(CONF_PRINTER_ENTITY)
        )
        same_printer = self._selected_printer == configured_printer
        current_connection = (
            self.config_entry.options.get(
                CONF_PRINTER_CONNECTION_ENTITY,
                self.config_entry.data.get(CONF_PRINTER_CONNECTION_ENTITY),
            ) if same_printer else ""
        )
        current_image = (
            self.config_entry.options.get(
                CONF_PRINTER_IMAGE_ENTITY,
                self.config_entry.data.get(CONF_PRINTER_IMAGE_ENTITY),
            ) if same_printer else ""
        )
        if user_input is not None:
            connection = user_input.get(CONF_PRINTER_CONNECTION_ENTITY)
            image = user_input.get(CONF_PRINTER_IMAGE_ENTITY, "")
            if connection:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_PRINTER_ENTITY: self._selected_printer,
                        CONF_PRINTER_ENTITIES: [self._selected_printer],
                        CONF_PRINTER_CONNECTION_ENTITY: connection,
                        CONF_PRINTER_IMAGE_ENTITY: image,
                    },
                )

        current_connection = current_connection or _suggested_entity(
            self.hass, self._selected_printer, "binary_sensor",
            ("_connection", "_konnektivitat")
        )
        current_image = current_image or _suggested_entity(
            self.hass, self._selected_printer, "image", ("_last_label_made",)
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_PRINTER_CONNECTION_ENTITY, default=current_connection
                ): _related_selector(self.hass, self._selected_printer, "binary_sensor"),
                vol.Optional(
                    CONF_PRINTER_IMAGE_ENTITY, default=current_image
                ): _related_selector(
                    self.hass, self._selected_printer, "image", optional=True
                ),
            }
        )
        return self.async_show_form(
            step_id="printer_entities",
            data_schema=schema,
            errors={"base": "no_connection_entity"} if user_input is not None else {},
        )
