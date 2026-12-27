"""Native image entity for the generated BamBuddy label preview."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    """Create the label preview image entity."""
    runtime = hass.data.setdefault(f"{DOMAIN}_runtime", {}).setdefault(
        entry.entry_id, {"preview_image": None, "preview_entity": None}
    )
    entity = BamBuddyLabelPreviewImage(hass, entry, runtime)
    runtime["preview_entity"] = entity
    async_add_entities([entity])


class BamBuddyLabelPreviewImage(ImageEntity):
    """Expose the latest generated label preview as a native HA image."""

    _attr_has_entity_name = False
    _attr_name = "Spool Label Print Vorschau"
    _attr_suggested_object_id = "spool_label_print_preview"
    _attr_content_type = "image/png"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, runtime: dict[str, Any]) -> None:
        super().__init__(hass)
        self._runtime = runtime
        self._attr_unique_id = f"{entry.entry_id}_label_preview"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"BamBuddy ({entry.title})",
            manufacturer="BamBuddy",
        )
        self._last_updated: datetime | None = None

    async def async_added_to_hass(self) -> None:
        """Publish the live entity reference only after HA has added it."""
        await super().async_added_to_hass()
        self._runtime["preview_entity"] = self

    async def async_will_remove_from_hass(self) -> None:
        """Clear the live reference when the entity is unloaded."""
        if self._runtime.get("preview_entity") is self:
            self._runtime["preview_entity"] = None
        await super().async_will_remove_from_hass()

    @property
    def available(self) -> bool:
        """The preview entity is available even before the first image exists."""
        return True

    @property
    def image_last_updated(self) -> datetime | None:
        """Return the time when the preview was last generated."""
        return self._last_updated

    async def async_image(self) -> bytes | None:
        """Return the most recently generated PNG."""
        return self._runtime.get("preview_image")

    def set_image(self, image: bytes) -> None:
        """Store a new PNG and update the entity state."""
        self._runtime["preview_image"] = image
        self._last_updated = datetime.now().astimezone()
        self.async_write_ha_state()

    def clear_image(self) -> None:
        """Clear the preview image and update the entity state."""
        self._runtime["preview_image"] = None
        self._last_updated = None
        self.async_write_ha_state()
