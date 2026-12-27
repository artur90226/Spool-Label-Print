"""Home Assistant integration for BamBuddy spool labels and NIIMBOT printing."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BamBuddyClient
from .const import CONF_API_KEY, CONF_BASE_URL, DOMAIN
from .services import async_setup_services

PLATFORMS = ["sensor", "select", "image", "binary_sensor", "button"]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register integration actions."""
    hass.data.setdefault(DOMAIN, {})
    hass.data.setdefault(f"{DOMAIN}_runtime", {})
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up BamBuddy and its native entities."""
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = BamBuddyClient(
        entry.data[CONF_BASE_URL],
        entry.data[CONF_API_KEY],
        async_get_clientsession(hass),
    )
    hass.data.setdefault(f"{DOMAIN}_runtime", {}).setdefault(
        entry.entry_id, {"preview_image": None, "preview_entity": None}
    )
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entities when integration options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload all platforms and clear runtime image data."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        hass.data.get(f"{DOMAIN}_runtime", {}).pop(entry.entry_id, None)
    return unload_ok
