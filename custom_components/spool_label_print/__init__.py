"""Home Assistant integration for BamBuddy spool sensors and NIIMBOT label printing."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BamBuddyClient
from .const import CONF_API_KEY, CONF_BASE_URL, DOMAIN
from .services import async_setup_services

PLATFORMS = ["sensor", "select"]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up integration services."""
    hass.data.setdefault(DOMAIN, {})
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a BamBuddy connection and its spool sensors."""
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = BamBuddyClient(
        entry.data[CONF_BASE_URL],
        entry.data[CONF_API_KEY],
        async_get_clientsession(hass),
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a BamBuddy connection and its platforms."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
