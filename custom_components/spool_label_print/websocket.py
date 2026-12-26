"""WebSocket API for the Spool Label Print dashboard card."""
from __future__ import annotations

import base64

import voluptuous as vol
from homeassistant.helpers import entity_registry as er
from homeassistant.components import websocket_api
from homeassistant.core import callback

from .const import (
    CONF_PRINTER_CONNECTION_ENTITY,
    CONF_PRINTER_ENTITIES,
    CONF_PRINTER_ENTITY,
    CONF_PRINTER_IMAGE_ENTITY,
    DOMAIN,
)
from .services import _send_png_to_niimbot


@callback
def async_register_websocket(hass):
    """Register card commands once."""
    if hass.data.get(f"{DOMAIN}_ws_registered"):
        return
    hass.data[f"{DOMAIN}_ws_registered"] = True

    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get_data"})
    @websocket_api.async_response
    async def get_data(hass, connection, msg):
        entries = [
            entry for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state.name == "LOADED"
        ]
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

        allowed = entry.options.get(
            CONF_PRINTER_ENTITIES,
            entry.data.get(
                CONF_PRINTER_ENTITIES,
                [entry.options.get(CONF_PRINTER_ENTITY) or entry.data.get(CONF_PRINTER_ENTITY)]
                if (entry.options.get(CONF_PRINTER_ENTITY) or entry.data.get(CONF_PRINTER_ENTITY))
                else [],
            ),
        )
        printers = []
        for entity_id in allowed:
            state = hass.states.get(entity_id)
            if state is not None:
                printers.append({
                    "entity_id": entity_id,
                    "name": state.name or entity_id,
                })
        default_printer = (
            entry.options.get(CONF_PRINTER_ENTITY)
            or entry.data.get(CONF_PRINTER_ENTITY)
            or (printers[0]["entity_id"] if printers else "")
        )
        printer_connection_entity = (
            entry.options.get(CONF_PRINTER_CONNECTION_ENTITY)
            or entry.data.get(CONF_PRINTER_CONNECTION_ENTITY)
        )
        printer_image_entity = (
            entry.options.get(CONF_PRINTER_IMAGE_ENTITY)
            or entry.data.get(CONF_PRINTER_IMAGE_ENTITY)
        )
        connection.send_result(msg["id"], {
            "entry_id": entry.entry_id,
            "spools": [
                {
                    "id": item["id"],
                    "label": " ".join(
                        str(item.get(key) or "").strip()
                        for key in ("brand", "material", "subtype", "color_name")
                    ).strip(),
                }
                for item in spools
                if isinstance(item.get("id"), int)
                and not isinstance(item.get("id"), bool)
            ],
            "printers": printers,
            "default_printer": default_printer,
            "printer_connection_entity": printer_connection_entity,
            "printer_image_entity": printer_image_entity,
        })

    @websocket_api.websocket_command({
        vol.Required("type"): f"{DOMAIN}/preview",
        vol.Required("entry_id"): str,
        vol.Required("spool_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    })
    @websocket_api.async_response
    async def preview(hass, connection, msg):
        client = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
        if client is None:
            connection.send_error(msg["id"], "not_found", "BamBuddy connection is not loaded")
            return
        try:
            png = await client.render_spool_label(msg["spool_id"])
            connection.send_result(msg["id"], {
                "image": "data:image/png;base64," + base64.b64encode(png).decode("ascii")
            })
        except Exception as err:
            connection.send_error(msg["id"], "preview_failed", str(err))

    @websocket_api.websocket_command({
        vol.Required("type"): f"{DOMAIN}/print",
        vol.Required("entry_id"): str,
        vol.Required("spool_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("printer_entity"): str,
        vol.Optional("copies", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=99)),
    })
    @websocket_api.async_response
    async def print_label(hass, connection, msg):
        entry = hass.config_entries.async_get_entry(msg["entry_id"])
        client = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
        allowed = (
            entry.options.get(
                CONF_PRINTER_ENTITIES,
                entry.data.get(CONF_PRINTER_ENTITIES, []),
            )
            if entry else []
        )
        if not allowed and entry:
            legacy = entry.options.get(CONF_PRINTER_ENTITY) or entry.data.get(CONF_PRINTER_ENTITY)
            allowed = [legacy] if legacy else []
        printer = msg.get("printer_entity") or (
            (entry.options.get(CONF_PRINTER_ENTITY) or entry.data.get(CONF_PRINTER_ENTITY)) if entry else None
        )
        if client is None or entry is None:
            connection.send_error(msg["id"], "not_found", "BamBuddy connection is not loaded")
            return
        if not printer or printer not in allowed:
            connection.send_error(msg["id"], "no_printer", "Choose one of the configured NIIMBOT printers")
            return
        connection_entity = (
            entry.options.get(CONF_PRINTER_CONNECTION_ENTITY)
            or entry.data.get(CONF_PRINTER_CONNECTION_ENTITY)
        )
        connection_state = hass.states.get(connection_entity) if connection_entity else None
        if connection_state is None or connection_state.state != "on":
            connection.send_error(msg["id"], "printer_offline", "The NIIMBOT printer is not connected")
            return
        try:
            png = await client.render_spool_label(msg["spool_id"])
            await _send_png_to_niimbot(hass, png, printer, copies=msg["copies"])
            connection.send_result(msg["id"], {
                "success": True,
                "image": "data:image/png;base64," + base64.b64encode(png).decode("ascii"),
            })
        except Exception as err:
            connection.send_error(msg["id"], "print_failed", str(err))

    websocket_api.async_register_command(hass, get_data)
    websocket_api.async_register_command(hass, preview)
    websocket_api.async_register_command(hass, print_label)
