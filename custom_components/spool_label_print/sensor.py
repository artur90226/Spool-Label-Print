"""Sensors exposing BamBuddy inventory spools as Home Assistant entities."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api import BamBuddyApiError, BamBuddyClient
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
SCAN_INTERVAL = timedelta(minutes=5)


class BamBuddySpoolCoordinator(DataUpdateCoordinator[dict[int, dict[str, Any]]]):
    """Fetch the active BamBuddy spool inventory."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: BamBuddyClient,
        entry: ConfigEntry,
    ) -> None:
        self.client = client
        super().__init__(
            hass,
            _LOGGER,
            name=f"BamBuddy spools {entry.title}",
            update_interval=SCAN_INTERVAL,
        )

    async def _async_update_data(self) -> dict[int, dict[str, Any]]:
        try:
            spools = await self.client.get_spools()
        except BamBuddyApiError as err:
            raise UpdateFailed(f"Could not update BamBuddy spool inventory: {err}") from err

        inventory: dict[int, dict[str, Any]] = {}
        for spool in spools:
            spool_id = spool.get("id")
            if isinstance(spool_id, bool) or not isinstance(spool_id, int):
                _LOGGER.warning("Skipping BamBuddy spool without a valid numeric id")
                continue
            inventory[spool_id] = spool
        return inventory


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    """Set up one sensor for each active BamBuddy spool."""
    client: BamBuddyClient = hass.data[DOMAIN][entry.entry_id]
    coordinator = BamBuddySpoolCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()

    known_ids = set(coordinator.data)
    async_add_entities(
        BamBuddySpoolSensor(coordinator, entry, spool_id)
        for spool_id in known_ids
    )

    def add_new_spools() -> None:
        """Create entities when new spools appear in the inventory."""
        new_ids = set(coordinator.data) - known_ids
        if not new_ids:
            return
        known_ids.update(new_ids)
        async_add_entities(
            BamBuddySpoolSensor(coordinator, entry, spool_id)
            for spool_id in sorted(new_ids)
        )

    coordinator.async_add_listener(add_new_spools)


class BamBuddySpoolSensor(CoordinatorEntity[BamBuddySpoolCoordinator], SensorEntity):
    """Represent one BamBuddy spool; the sensor state is its numeric spool ID."""

    _attr_has_entity_name = False
    _attr_icon = "mdi:printer-3d-nozzle"

    def __init__(
        self,
        coordinator: BamBuddySpoolCoordinator,
        entry: ConfigEntry,
        spool_id: int,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._spool_id = spool_id
        self._attr_unique_id = f"{entry.entry_id}_spool_{spool_id}"
        self._attr_name = f"BamBuddy Spool {spool_id}"
        self._attr_suggested_object_id = f"bambuddy_spool_{spool_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"BamBuddy ({entry.title})",
            manufacturer="BamBuddy",
            configuration_url=entry.data.get("base_url"),
        )

    @property
    def available(self) -> bool:
        return super().available and self._spool_id in self.coordinator.data

    @property
    def native_value(self) -> int:
        """Expose the stable BamBuddy spool ID as the entity state."""
        return self._spool_id

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the spool record fields as entity attributes."""
        return dict(self.coordinator.data.get(self._spool_id, {}))
