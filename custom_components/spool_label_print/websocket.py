"""WebSocket API for the Spool Label Print dashboard card."""
from __future__ import annotations
import base64
import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import callback
from .const import CONF_PRINTER_ENTITY, DOMAIN
from .services import _send_png_to_niimbot

@callback
def async_register_websocket(hass):
    if hass.data.get(f"{DOMAIN}_ws_registered"):
        return
    hass.data[f"{DOMAIN}_ws_registered"] = True

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get_data"})
    @websocket_api.async_response
    async def get_data(hass, connection, msg):
        entries = hass.config_entries.async_entries(DOMAIN)
        if not entries:
            connection.send_error(msg["id"], "not_found", "No BamBuddy connection configured")
            return
        entry = entries[0]
        client = hass.data.get(DOMAIN, {}).get(entry.entry_id)
        if client is None:
            connection.send_error(msg["id"], "not_ready", "BamBuddy connection is not loaded")
            return
        try:
            spools = await client.get_spools()
        except Exception as err:
            connection.send_error(msg["id"], "bambuddy_error", str(err))
            return
        printers = [{"entity_id": s.entity_id, "name": s.name or s.entity_id} for s in hass.states.async_all("image")]
        connection.send_result(msg["id"], {
            "entry_id": entry.entry_id,
            "spools": [{"id": x["id"], "label": " ".join(str(x.get(k) or "").strip() for k in ("brand", "material", "subtype", "color_name")).strip()} for x in spools if isinstance(x.get("id"), int) and not isinstance(x.get("id"), bool)],
            "printers": printers,
            "default_printer": entry.options.get(CONF_PRINTER_ENTITY, "")
        })

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/preview", vol.Required("entry_id"): str, vol.Required("spool_id"): vol.Coerce(int)})
    @websocket_api.async_response
    async def preview(hass, connection, msg):
        client = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
        if client is None:
            connection.send_error(msg["id"], "not_found", "BamBuddy connection is not loaded")
            return
        try:
            png = await client.render_spool_label(msg["spool_id"])
            connection.send_result(msg["id"], {"image": "data:image/png;base64," + base64.b64encode(png).decode("ascii")})
        except Exception as err:
            connection.send_error(msg["id"], "preview_failed", str(err))

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/print", vol.Required("entry_id"): str, vol.Required("spool_id"): vol.Coerce(int), vol.Optional("printer_entity"): str, vol.Optional("copies", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=99))})
    @websocket_api.async_response
    async def print_label(hass, connection, msg):
        entry = hass.config_entries.async_get_entry(msg["entry_id"])
        client = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
        printer = msg.get("printer_entity") or (entry.options.get(CONF_PRINTER_ENTITY) if entry else None)
        if client is None or entry is None:
            connection.send_error(msg["id"], "not_found", "BamBuddy connection is not loaded")
            return
        if not printer:
            connection.send_error(msg["id"], "no_printer", "Choose a printer in integration options or the card")
            return
        try:
            png = await client.render_spool_label(msg["spool_id"])
            await _send_png_to_niimbot(hass, png, printer, copies=msg["copies"])
            connection.send_result(msg["id"], {"success": True})
        except Exception as err:
            connection.send_error(msg["id"], "print_failed", str(err))

    websocket_api.async_register_command(hass, get_data)
    websocket_api.async_register_command(hass, preview)
    websocket_api.async_register_command(hass, print_label)
