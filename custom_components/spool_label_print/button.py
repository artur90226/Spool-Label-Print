"""Native preview, print and printer-check buttons."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .services import async_run_configured_button_action


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    """Create the integration buttons."""
    async_add_entities([
        SpoolLabelActionButton(hass, entry, "preview", "Vorschau", "mdi:eye"),
        SpoolLabelActionButton(hass, entry, "print", "Drucken", "mdi:printer"),
        SpoolLabelActionButton(hass, entry, "check", "NIIMBOT prüfen", "mdi:printer-check"),
    ])


class SpoolLabelActionButton(ButtonEntity):
    """Run a native workflow or the configured printer check."""

    _attr_has_entity_name = False

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, action: str, name: str, icon: str) -> None:
        self.hass = hass
        self.entry = entry
        self.action = action
        self._attr_name = f"Spool Label Print {name}"
        object_ids = {
            "preview": "spool_label_print_vorschau",
            "print": "spool_label_print_drucken",
            "check": "spool_label_print_niimbot_pruefen",
        }
        self._attr_suggested_object_id = object_ids[action]
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_{action}_button"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"Spool Label Print ({entry.title})",
            manufacturer="Spool Label Print",
        )

    async def async_press(self) -> None:
        """Execute the selected button action."""
        await async_run_configured_button_action(self.hass, self.entry, self.action)
