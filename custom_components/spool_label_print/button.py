"""Configurable preview and print buttons for Spool Label Print."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo

from .const import CONF_PRINTER_CONNECTION_ENTITY, DOMAIN
from .services import async_run_configured_button_action


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    async_add_entities([
        SpoolLabelActionButton(hass, entry, "preview", "Vorschau", "mdi:eye"),
        SpoolLabelActionButton(hass, entry, "print", "Drucken", "mdi:printer"),
    ])


class SpoolLabelActionButton(ButtonEntity):
    """Run the action sequence configured in the integration options."""

    _attr_has_entity_name = False

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, action: str, name: str, icon: str) -> None:
        self.hass = hass
        self.entry = entry
        self.action = action
        self._attr_name = f"Spool Label Print {name}"
        self._attr_suggested_object_id = "spool_label_print_vorschau" if action == "preview" else "spool_label_print_drucken"
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_{action}_button"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"Spool Label Print ({entry.title})",
            manufacturer="Spool Label Print",
        )

    @property
    def available(self) -> bool:
        if self.action != "print":
            return True
        source = self.entry.options.get(CONF_PRINTER_CONNECTION_ENTITY) or self.entry.data.get(CONF_PRINTER_CONNECTION_ENTITY)
        state = self.hass.states.get(source) if source else None
        return state is not None and state.state == "on"

    async def async_press(self) -> None:
        await async_run_configured_button_action(self.hass, self.entry, self.action)
