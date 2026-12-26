"""Home Assistant integration for BamBuddy spool labels and NIIMBOT printing."""
from __future__ import annotations
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .api import BamBuddyClient
from .const import CONF_API_KEY, CONF_BASE_URL, DOMAIN
from .services import async_setup_services
from .websocket import async_register_websocket

PLATFORMS = ["sensor", "select"]

async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    hass.data.setdefault(DOMAIN, {})
    async_setup_services(hass)
    async_register_websocket(hass)
    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = BamBuddyClient(entry.data[CONF_BASE_URL], entry.data[CONF_API_KEY], async_get_clientsession(hass))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return ok
