"""Sensors exposing BamBuddy inventory spools as Home Assistant entities."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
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
        self._attr_suggested_object_id = f"bambuddy_spool_{spool_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"BamBuddy ({entry.title})",
            manufacturer="BamBuddy",
            configuration_url=entry.data.get("base_url"),
        )

    @property
    def name(self) -> str:
        """Build a readable name from manufacturer, material, color and ID."""
        spool = self.coordinator.data.get(self._spool_id, {})
        parts = [
            str(spool.get("brand") or "").strip(),
            str(spool.get("material") or "").strip(),
            str(spool.get("subtype") or "").strip(),
            str(spool.get("color_name") or "").strip(),
        ]
        description = " ".join(part for part in parts if part) or "BamBuddy Spool"
        return f"{description} (#{self._spool_id})"

    @property
    def available(self) -> bool:
        return super().available and self._spool_id in self.coordinator.data

    @property
    def native_value(self) -> int:
        """Expose the stable BamBuddy spool ID as the entity state."""
        return self._spool_id

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose every BamBuddy field plus a German, clearly labelled view."""
        spool = dict(self.coordinator.data.get(self._spool_id, {}))

        field_labels = {
            "id": "Spulen-ID",
            "material": "Material",
            "subtype": "Material-Untertyp",
            "brand": "Hersteller",
            "color_name": "Farbe",
            "rgba": "Farbe (RGBA)",
            "extra_colors": "Zusätzliche Farben",
            "effect_type": "Materialeffekt",
            "label_weight": "Filament-Nettogewicht laut Etikett (g)",
            "core_weight": "Leergewicht der Spule (g)",
            "core_weight_catalog_id": "Leergewicht-Katalog-ID",
            "weight_used": "Verbrauchtes Filament (g)",
            "weight_used_baseline": "Verbrauchs-Basiswert (g)",
            "slicer_filament": "Slicer-Filament-ID",
            "slicer_filament_name": "Slicer-Filamentname",
            "nozzle_temp_min": "Minimale Düsentemperatur (°C)",
            "nozzle_temp_max": "Maximale Düsentemperatur (°C)",
            "note": "Notiz",
            "tag_uid": "Tag-UID",
            "tray_uuid": "Tray-UUID",
            "data_origin": "Datenherkunft",
            "tag_type": "Tag-Typ",
            "cost_per_kg": "Kosten pro kg",
            "weight_locked": "Gewicht gesperrt",
            "last_scale_weight": "Letztes Waagengewicht (g)",
            "last_weighed_at": "Zuletzt gewogen am",
            "category": "Kategorie",
            "low_stock_threshold_pct": "Mindestbestand-Schwelle (%)",
            "material_number": "Material-/Artikelnummer",
            "storage_location": "Lagerort",
            "location_id": "Lagerort-ID",
            "added_full": "Als volle Spule hinzugefügt",
            "last_used": "Zuletzt verwendet",
            "last_dried_at": "Zuletzt getrocknet am",
            "last_dried_temp": "Letzte Trocknungstemperatur (°C)",
            "last_dried_hours": "Letzte Trocknungsdauer (h)",
            "encode_time": "Tag-Kodierungszeit",
            "archived_at": "Archiviert am",
            "created_at": "Erstellt am",
            "updated_at": "Zuletzt geändert am",
            "k_profiles": "Kalibrierungsprofile",
            "suppliers": "Zugeordnete Lieferanten",
        }

        filament = {
            label: spool[key]
            for key, label in field_labels.items()
            if key in spool
        }
        return {
            **spool,
            "spool_id": self._spool_id,
            "filament": filament,
            "attribute_labels_de": field_labels,
        }
