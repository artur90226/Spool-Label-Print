"""Mirror the configured NIIMBOT connection state as a Spool Label Print entity."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_state_change_event

from .const import CONF_PRINTER_CONNECTION_ENTITY, DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    async_add_entities([SpoolLabelPrinterOnline(hass, entry)])


class SpoolLabelPrinterOnline(BinarySensorEntity):
    """Expose the selected NIIMBOT online state under this integration."""

    _attr_has_entity_name = False
    _attr_name = "Spool Label Print NIIMBOT verbunden"
    _attr_suggested_object_id = "spool_label_print_niimbot_verbunden"
    _attr_icon = "mdi:printer-wireless"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._source = entry.options.get(CONF_PRINTER_CONNECTION_ENTITY) or entry.data.get(CONF_PRINTER_CONNECTION_ENTITY)
        self._attr_unique_id = f"{entry.entry_id}_printer_online"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"Spool Label Print ({entry.title})",
            manufacturer="Spool Label Print",
        )

    @property
    def is_on(self) -> bool:
        state = self.hass.states.get(self._source) if self._source else None
        return state is not None and state.state == "on"

    @property
    def available(self) -> bool:
        state = self.hass.states.get(self._source) if self._source else None
        return state is not None and state.state not in ("unknown", "unavailable")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def state_changed(event) -> None:
            self.async_write_ha_state()

        if self._source:
            self.async_on_remove(
                async_track_state_change_event(self.hass, [self._source], state_changed)
            )
