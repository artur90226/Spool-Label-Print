"""Dropdown selector for the BamBuddy spool inventory."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.components.select import SelectEntity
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
EMPTY_OPTION = "Keine Auswahl"

FIELD_LABELS_DE = {
    "id": "Spulen-ID",
    "material": "Material",
    "subtype": "Material-Untertyp",
    "brand": "Marke",
    "color_name": "Farbname",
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


class BamBuddySelectCoordinator(DataUpdateCoordinator[dict[int, dict[str, Any]]]):
    """Fetch the active BamBuddy spool inventory for the dropdown."""

    def __init__(self, hass: HomeAssistant, client: BamBuddyClient, entry: ConfigEntry) -> None:
        self.client = client
        super().__init__(
            hass,
            _LOGGER,
            name=f"BamBuddy spool selector {entry.title}",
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


class BamBuddySpoolSelect(CoordinatorEntity[BamBuddySelectCoordinator], SelectEntity):
    """Select one spool and expose its complete record as entity attributes."""

    _attr_has_entity_name = True
    _attr_name = "Spule"
    _attr_icon = "mdi:database-search"

    def __init__(
        self,
        coordinator: BamBuddySelectCoordinator,
        entry: ConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._selected_spool_id: int | None = None
        self._entry_id = entry.entry_id
        self._attr_unique_id = f"{entry.entry_id}_spool_selector"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"BamBuddy ({entry.title})",
            manufacturer="BamBuddy",
            configuration_url=entry.data.get("base_url"),
        )

    @staticmethod
    def _option_label(spool_id: int, spool: dict[str, Any]) -> str:
        parts = [
            str(spool.get("brand") or "").strip(),
            str(spool.get("material") or "").strip(),
            str(spool.get("subtype") or "").strip(),
            str(spool.get("color_name") or "").strip(),
        ]
        description = " ".join(part for part in parts if part) or "Unbenannte Spule"
        return f"{description} (#{spool_id})"

    @property
    def options(self) -> list[str]:
        return [EMPTY_OPTION] + [
            self._option_label(spool_id, spool)
            for spool_id, spool in sorted(self.coordinator.data.items())
        ]

    @property
    def current_option(self) -> str | None:
        if self._selected_spool_id not in self.coordinator.data:
            return EMPTY_OPTION
        return self._option_label(
            self._selected_spool_id,
            self.coordinator.data[self._selected_spool_id],
        )

    async def async_select_option(self, option: str) -> None:
        """Remember the selected spool ID from its unique display option."""
        for spool_id, spool in self.coordinator.data.items():
            if option == self._option_label(spool_id, spool):
                self._selected_spool_id = spool_id
                self.async_write_ha_state()
                return
        if option == EMPTY_OPTION:
            self._selected_spool_id = None
            runtime = self.hass.data.get(f"{DOMAIN}_runtime", {}).get(self._entry_id)
            preview_entity = runtime.get("preview_entity") if runtime else None
            if preview_entity is not None:
                preview_entity.clear_image()
            self.async_write_ha_state()
            return
        raise ValueError(f"Unknown BamBuddy spool option: {option}")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the complete selected spool record and labelled fields."""
        if self._selected_spool_id not in self.coordinator.data:
            return {
                "selected_spool_id": self._selected_spool_id,
                "message": "Bitte eine Spule aus der Auswahlliste wählen.",
            }

        spool = dict(self.coordinator.data[self._selected_spool_id])
        labelled = {
            label: spool[key]
            for key, label in FIELD_LABELS_DE.items()
            if key in spool
        }
        return {
            **spool,
            "selected_spool_id": self._selected_spool_id,
            "filament": labelled,
            "attribute_labels_de": FIELD_LABELS_DE,
        }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    """Set up the BamBuddy spool dropdown."""
    client: BamBuddyClient = hass.data[DOMAIN][entry.entry_id]
    coordinator = BamBuddySelectCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()
    async_add_entities([BamBuddySpoolSelect(coordinator, entry)])
