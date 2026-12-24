"""Home Assistant actions that render BamBuddy labels and hand PNGs to hass-niimbot."""

from __future__ import annotations

import base64
import binascii
import re

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .api import BamBuddyApiError, png_dimensions
from .const import (
    DEFAULT_LABEL_DPI,
    DEFAULT_LABEL_TEMPLATE,
    DOMAIN,
    MAX_DATA_URI_CHARS,
    MAX_IMAGE_BYTES,
    NIIMBOT_MAX_WIDTH,
    SERVICE_PRINT_PNG,
    SERVICE_PRINT_SPOOL_LABEL,
)

DATA_URI_RE = re.compile(r"^data:image/png;base64,([A-Za-z0-9+/=]+)$")

_COMMON_PRINT_FIELDS = {
    vol.Required("printer_entity"): str,
    vol.Optional("copies", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=99)),
    vol.Optional("density"): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
    vol.Optional("label_type"): vol.All(vol.Coerce(int), vol.Range(min=1, max=11)),
    vol.Optional("preview", default=False): bool,
}

PRINT_SPOOL_SCHEMA = vol.Schema(
    {
        vol.Required("spool_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        **_COMMON_PRINT_FIELDS,
        vol.Optional("bambuddy_entry_id"): str,
    }
)

PRINT_PNG_SCHEMA = vol.Schema(
    {
        vol.Required("image"): str,
        **_COMMON_PRINT_FIELDS,
    }
)


def _decode_png_data_uri(value: str) -> bytes:
    """Validate and decode a PNG data URI."""
    if len(value) > MAX_DATA_URI_CHARS:
        raise ServiceValidationError("PNG data URI is too large.")
    match = DATA_URI_RE.fullmatch(value)
    if not match:
        raise ServiceValidationError("image must be a data:image/png;base64,... URI.")
    try:
        raw = base64.b64decode(match.group(1), validate=True)
    except (binascii.Error, ValueError) as err:
        raise ServiceValidationError("PNG data URI contains invalid base64.") from err
    if len(raw) > MAX_IMAGE_BYTES:
        raise ServiceValidationError("PNG image exceeds the 8 MB safety limit.")
    try:
        png_dimensions(raw)
    except BamBuddyApiError as err:
        raise ServiceValidationError(str(err)) from err
    return raw


def _encode_png_data_uri(raw: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(raw).decode("ascii")


def _get_bambuddy_client(hass: HomeAssistant, entry_id: str | None):
    clients = hass.data.get(DOMAIN, {})
    if entry_id:
        client = clients.get(entry_id)
        if client is None:
            raise HomeAssistantError("The selected BamBuddy connection is not loaded.")
        return client
    if len(clients) == 1:
        return next(iter(clients.values()))
    if not clients:
        raise HomeAssistantError("Configure Spool Label Print with BamBuddy first.")
    raise HomeAssistantError(
        "More than one BamBuddy connection is configured; set bambuddy_entry_id."
    )


async def _send_png_to_niimbot(
    hass: HomeAssistant,
    raw_png: bytes,
    printer_entity: str,
    *,
    copies: int = 1,
    density: int | None = None,
    label_type: int | None = None,
    preview: bool = False,
) -> None:
    """Render the supplied PNG through hass-niimbot's supported print action."""
    if not hass.services.has_service("niimbot", "print"):
        raise HomeAssistantError(
            "The hass-niimbot integration is not loaded. Set up your NIIMBOT B1 first."
        )

    width, height = png_dimensions(raw_png)
    if width > NIIMBOT_MAX_WIDTH:
        raise ServiceValidationError(
            f"Label image is {width}px wide; the NIIMBOT B1 printhead supports up to "
            f"{NIIMBOT_MAX_WIDTH}px. Choose BamBuddy's box_40x30 template."
        )

    payload = [
        {
            "type": "dlimg",
            "x": 0,
            "y": 0,
            "url": _encode_png_data_uri(raw_png),
            "xsize": width,
            "ysize": height,
            "mode": "contain",
        }
    ]
    niimbot_data: dict = {
        "payload": payload,
        "width": width,
        "height": height,
        "copies": copies,
        "preview": preview,
    }
    if density is not None:
        niimbot_data["density"] = density
    if label_type is not None:
        niimbot_data["label_type"] = label_type

    await hass.services.async_call(
        "niimbot",
        "print",
        niimbot_data,
        target={"entity_id": printer_entity},
        blocking=True,
    )


async def _async_print_spool_label(hass: HomeAssistant, call: ServiceCall) -> None:
    client = _get_bambuddy_client(
        hass,
        call.data.get("bambuddy_entry_id"),
    )
    try:
        png = await client.render_spool_label(
            call.data["spool_id"],
            template=DEFAULT_LABEL_TEMPLATE,
            dpi=DEFAULT_LABEL_DPI,
        )
    except BamBuddyApiError as err:
        raise HomeAssistantError(str(err)) from err

    await _send_png_to_niimbot(
        hass,
        png,
        call.data["printer_entity"],
        copies=call.data.get("copies", 1),
        density=call.data.get("density"),
        label_type=call.data.get("label_type"),
        preview=call.data.get("preview", False),
    )


async def _async_print_png(hass: HomeAssistant, call: ServiceCall) -> None:
    png = _decode_png_data_uri(call.data["image"])
    await _send_png_to_niimbot(
        hass,
        png,
        call.data["printer_entity"],
        copies=call.data.get("copies", 1),
        density=call.data.get("density"),
        label_type=call.data.get("label_type"),
        preview=call.data.get("preview", False),
    )


def async_setup_services(hass: HomeAssistant) -> None:
    """Register actions once per Home Assistant instance."""
    if hass.services.has_service(DOMAIN, SERVICE_PRINT_SPOOL_LABEL):
        return

    async def handle_print_spool_label(call: ServiceCall) -> None:
        await _async_print_spool_label(hass, call)

    async def handle_print_png(call: ServiceCall) -> None:
        await _async_print_png(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_PRINT_SPOOL_LABEL,
        handle_print_spool_label,
        schema=PRINT_SPOOL_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PRINT_PNG,
        handle_print_png,
        schema=PRINT_PNG_SCHEMA,
    )
