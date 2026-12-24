"""PNG hand-off to the existing hass-niimbot integration.

The label artwork is not re-created here. A PNG exported by BamBuddy can be
passed as a data URI and rendered by imagespec's dlimg element.
"""

from __future__ import annotations

import base64
import binascii
import re

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .const import DOMAIN, MAX_DATA_URI_CHARS, SERVICE_PRINT_PNG

PNG_DATA_URI_RE = re.compile(r"^data:image/png;base64,([A-Za-z0-9+/=]+)$")

PRINT_PNG_SCHEMA = vol.Schema(
    {
        vol.Required("image"): str,
        vol.Required("printer_entity"): str,
        vol.Required("width"): vol.All(vol.Coerce(int), vol.Range(min=1, max=1600)),
        vol.Required("height"): vol.All(vol.Coerce(int), vol.Range(min=1, max=1600)),
        vol.Optional("copies", default=1): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=99)
        ),
        vol.Optional("density"): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
        vol.Optional("label_type"): vol.All(vol.Coerce(int), vol.Range(min=1, max=11)),
        vol.Optional("preview", default=False): bool,
    }
)


def _validate_png_data_uri(value: str) -> None:
    if len(value) > MAX_DATA_URI_CHARS:
        raise ServiceValidationError("PNG data URI is too large (maximum about 6 MB).")
    match = PNG_DATA_URI_RE.fullmatch(value)
    if not match:
        raise ServiceValidationError(
            "image must be a PNG data URI: data:image/png;base64,..."
        )
    try:
        raw = base64.b64decode(match.group(1), validate=True)
    except (binascii.Error, ValueError) as err:
        raise ServiceValidationError("PNG data URI contains invalid base64.") from err
    if not raw.startswith(bytes((137, 80, 78, 71, 13, 10, 26, 10))):
        raise ServiceValidationError("The supplied data is not a valid PNG file.")


async def _async_print_png(hass: HomeAssistant, call: ServiceCall) -> None:
    """Pass the exported PNG to hass-niimbot without re-drawing its contents."""
    data = dict(call.data)
    image = data.pop("image")
    printer_entity = data.pop("printer_entity")
    width = data.pop("width")
    height = data.pop("height")
    _validate_png_data_uri(image)

    payload = [
        {
            "type": "dlimg",
            "x": 0,
            "y": 0,
            "url": image,
            "xsize": width,
            "ysize": height,
            "mode": "contain",
        }
    ]

    niimbot_data = {
        "entity_id": printer_entity,
        "payload": payload,
        "width": width,
        "height": height,
        "copies": data.pop("copies", 1),
        "preview": data.pop("preview", False),
    }
    for optional in ("density", "label_type"):
        if optional in data:
            niimbot_data[optional] = data[optional]

    if not hass.services.has_service("niimbot", "print"):
        raise HomeAssistantError(
            "The hass-niimbot integration is not loaded. Install and configure it first."
        )

    await hass.services.async_call(
        "niimbot", "print", niimbot_data, blocking=True
    )


def async_setup_services(hass: HomeAssistant) -> None:
    """Register Spool Label Print actions."""

    async def handle_print_png(call: ServiceCall) -> None:
        await _async_print_png(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_PRINT_PNG,
        handle_print_png,
        schema=PRINT_PNG_SCHEMA,
    )
