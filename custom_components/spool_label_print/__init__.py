"""Home Assistant integration for BamBuddy label printing on NIIMBOT."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BamBuddyClient
from .const import CONF_API_KEY, CONF_BASE_URL, DOMAIN
from .services import async_setup_services


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up integration services."""
    hass.data.setdefault(DOMAIN, {})
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a configured BamBuddy connection."""
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = BamBuddyClient(
        entry.data[CONF_BASE_URL],
        entry.data[CONF_API_KEY],
        async_get_clientsession(hass),
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a BamBuddy connection."""
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return True
