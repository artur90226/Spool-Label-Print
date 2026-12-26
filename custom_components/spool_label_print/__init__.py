"""Home Assistant integration for BamBuddy spool labels and NIIMBOT printing."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import BamBuddyClient
from .const import CONF_API_KEY, CONF_BASE_URL, DOMAIN
from .services import async_setup_services
from .websocket import async_register_websocket

PLATFORMS = ["sensor", "select"]
STATIC_URL = f"/{DOMAIN}"
STATIC_DIR = Path(__file__).parent / "www"
CARD_URL = f"{STATIC_URL}/spool-label-print-card.js?v=20261226-2"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve the bundled Lovelace card and register integration services."""
    hass.data.setdefault(DOMAIN, {})
    async_setup_services(hass)
    async_register_websocket(hass)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(STATIC_DIR), False)]
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up BamBuddy and load the bundled frontend card."""
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = BamBuddyClient(
        entry.data[CONF_BASE_URL],
        entry.data[CONF_API_KEY],
        async_get_clientsession(hass),
    )
    add_extra_js_url(hass, CARD_URL)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload platforms and remove the frontend module when no entry remains."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        if not any(
            other.state is ConfigEntryState.LOADED
            for other in hass.config_entries.async_entries(DOMAIN)
            if other.entry_id != entry.entry_id
        ):
            remove_extra_js_url(hass, CARD_URL)
    return unload_ok
