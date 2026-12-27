"""Home Assistant actions that render BamBuddy labels and hand PNGs to hass-niimbot."""

from __future__ import annotations

import base64
import binascii
import re

import aiohttp
from yarl import URL

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.script import Script

from .api import BamBuddyApiError, png_dimensions
from .const import (
    DEFAULT_LABEL_DPI,
    DEFAULT_LABEL_TEMPLATE,
    CONF_PREVIEW_ACTION,
    CONF_PRINT_ACTION,
    CONF_PRINTER_CONNECTION_ENTITY,
    CONF_PRINTER_ENTITY,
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

def _validate_spool_source(data: dict) -> dict:
    """Require exactly one source: ID, individual sensor, or dropdown entity."""
    sources = ("spool_id", "spool_entity", "spool_select_entity")
    if sum(source in data for source in sources) != 1:
        raise vol.Invalid(
            "Provide exactly one of spool_id, spool_entity, or spool_select_entity."
        )
    return data


PRINT_SPOOL_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Optional("spool_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Optional("spool_entity"): str,
            vol.Optional("spool_select_entity"): str,
            **_COMMON_PRINT_FIELDS,
            vol.Optional("bambuddy_entry_id"): str,
        }
    ),
    _validate_spool_source,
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
        raise ServiceValidationError("Invalid PNG data URI.")
    try:
        raw = base64.b64decode(match.group(1), validate=True)
    except (binascii.Error, ValueError) as err:
        raise ServiceValidationError("PNG data URI contains invalid base64.") from err
    return _validate_png(raw)


def _validate_png(raw: bytes) -> bytes:
    """Validate PNG size and dimensions."""
    if len(raw) > MAX_IMAGE_BYTES:
        raise ServiceValidationError("PNG image exceeds the 8 MB safety limit.")
    try:
        png_dimensions(raw)
    except BamBuddyApiError as err:
        raise ServiceValidationError(str(err)) from err
    return raw


async def _load_png(hass: HomeAssistant, value: str) -> bytes:
    """Load a PNG from a data URI or an absolute HTTP(S) URL."""
    if value.startswith("data:"):
        return _validate_png(_decode_png_data_uri(value))

    try:
        url = URL(value)
    except (TypeError, ValueError) as err:
        raise ServiceValidationError(
            "image must be a PNG data URI or an absolute HTTP(S) URL."
        ) from err

    if url.scheme not in ("http", "https") or not url.host or url.user or url.password:
        raise ServiceValidationError(
            "image URL must use HTTP or HTTPS and must not contain credentials."
        )

    session = async_get_clientsession(hass)
    try:
        async with session.get(
            str(url),
            timeout=aiohttp.ClientTimeout(total=20),
            allow_redirects=False,
        ) as response:
            if response.status != 200:
                raise HomeAssistantError(
                    f"Could not load PNG URL (HTTP {response.status})."
                )
            content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
            if content_type not in ("image/png", "application/octet-stream"):
                raise ServiceValidationError(
                    f"URL returned {content_type or 'an unknown content type'}, not PNG."
                )
            raw = await response.content.read(MAX_IMAGE_BYTES + 1)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(f"Could not download PNG from URL: {err}") from err

    return _validate_png(raw)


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
    if "spool_id" in call.data:
        spool_id = call.data["spool_id"]
    elif "spool_entity" in call.data:
        spool_entity_id = call.data["spool_entity"]
        if not spool_entity_id.startswith("sensor."):
            raise ServiceValidationError("spool_entity must be a BamBuddy spool sensor.")
        spool_state = hass.states.get(spool_entity_id)
        if spool_state is None or spool_state.state in ("unknown", "unavailable"):
            raise HomeAssistantError(
                f"The selected BamBuddy spool entity {spool_entity_id} is unavailable."
            )
        try:
            spool_id = int(spool_state.state)
        except (TypeError, ValueError) as err:
            raise ServiceValidationError(
                "The selected BamBuddy spool entity does not contain a numeric spool ID."
            ) from err
        if spool_id < 1:
            raise ServiceValidationError("The selected BamBuddy spool ID must be positive.")
    else:
        select_entity_id = call.data["spool_select_entity"]
        if not select_entity_id.startswith("select."):
            raise ServiceValidationError(
                "spool_select_entity must be a BamBuddy spool dropdown entity."
            )
        select_state = hass.states.get(select_entity_id)
        if select_state is None or select_state.state in ("unknown", "unavailable"):
            raise HomeAssistantError(
                f"The selected BamBuddy dropdown {select_entity_id} is unavailable."
            )
        selected_id = select_state.attributes.get("selected_spool_id")
        if isinstance(selected_id, bool) or not isinstance(selected_id, int) or selected_id < 1:
            raise ServiceValidationError(
                "Choose a spool in the BamBuddy dropdown before printing."
            )
        spool_id = selected_id

    client = _get_bambuddy_client(
        hass,
        call.data.get("bambuddy_entry_id"),
    )
    try:
        png = await client.render_spool_label(
            spool_id,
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
    png = await _load_png(hass, call.data["image"])
    await _send_png_to_niimbot(
        hass,
        png,
        call.data["printer_entity"],
        copies=call.data.get("copies", 1),
        density=call.data.get("density"),
        label_type=call.data.get("label_type"),
        preview=call.data.get("preview", False),
    )


async def _get_selected_spool_id(hass: HomeAssistant) -> int:
    """Resolve the selected spool ID from this integration's dropdown entity."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    select_entity_id = next(
        (
            entity.entity_id
            for entity in registry.entities.values()
            if entity.platform == DOMAIN and entity.entity_id.startswith("select.")
            and entity.unique_id.endswith("_spool_selector")
        ),
        "select.bambuddy_spule",
    )
    state = hass.states.get(select_entity_id)
    if state is None or state.state in ("unknown", "unavailable"):
        raise HomeAssistantError("The BamBuddy Filament-Auswahl ist nicht verfügbar.")
    spool_id = state.attributes.get("selected_spool_id")
    if isinstance(spool_id, bool) or not isinstance(spool_id, int) or spool_id < 1:
        raise ServiceValidationError("Bitte zuerst ein Filament in der BamBuddy-Auswahl auswählen.")
    return spool_id


def _get_single_entry(hass: HomeAssistant):
    """Return the single configured BamBuddy entry and client."""
    entries = [
        entry for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state.name == "LOADED"
    ]
    if len(entries) != 1:
        raise HomeAssistantError(
            "Für diese Aktion muss genau eine geladene BamBuddy-Verbindung eingerichtet sein."
        )
    entry = entries[0]
    client = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if client is None:
        raise HomeAssistantError("Die BamBuddy-Verbindung ist nicht geladen.")
    return entry, client


async def _async_preview_selected(hass: HomeAssistant) -> None:
    """Render the currently selected spool and update the native image entity."""
    entry, client = _get_single_entry(hass)
    spool_id = await _get_selected_spool_id(hass)
    try:
        png = await client.render_spool_label(spool_id)
    except BamBuddyApiError as err:
        raise HomeAssistantError(str(err)) from err

    runtime = hass.data.setdefault(f"{DOMAIN}_runtime", {}).get(entry.entry_id)
    if runtime is None or runtime.get("preview_entity") is None:
        raise HomeAssistantError("Die Vorschau-Image-Entity ist noch nicht verfügbar.")
    runtime["preview_entity"].set_image(png)


async def _async_print_selected(hass: HomeAssistant) -> None:
    """Render the selected spool and print it using the configured NIIMBOT."""
    entry, client = _get_single_entry(hass)
    spool_id = await _get_selected_spool_id(hass)
    printer = entry.options.get("printer_entity") or entry.data.get("printer_entity")
    connection_entity = (
        entry.options.get("printer_connection_entity")
        or entry.data.get("printer_connection_entity")
    )
    if not printer:
        raise HomeAssistantError("In den Integrationseinstellungen ist kein NIIMBOT-Drucker gewählt.")
    connection = hass.states.get(connection_entity) if connection_entity else None
    if connection is None or connection.state != "on":
        raise HomeAssistantError("Der NIIMBOT-Drucker ist nicht verbunden.")

    try:
        png = await client.render_spool_label(spool_id)
    except BamBuddyApiError as err:
        raise HomeAssistantError(str(err)) from err

    await _send_png_to_niimbot(hass, png, printer, copies=1)



async def async_run_configured_button_action(hass: HomeAssistant, entry, action: str) -> None:
    """Render the selected spool, update preview, then run its configured action sequence."""
    if action not in ("preview", "print"):
        raise ServiceValidationError("Unknown Spool Label Print button action.")
    client = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if client is None:
        raise HomeAssistantError("Die BamBuddy-Verbindung ist nicht geladen.")
    spool_id = await _get_selected_spool_id(hass)
    printer = entry.options.get(CONF_PRINTER_ENTITY) or entry.data.get(CONF_PRINTER_ENTITY)
    connection_entity = entry.options.get(CONF_PRINTER_CONNECTION_ENTITY) or entry.data.get(CONF_PRINTER_CONNECTION_ENTITY)
    if action == "print":
        connection = hass.states.get(connection_entity) if connection_entity else None
        if connection is None or connection.state != "on":
            raise HomeAssistantError("Der NIIMBOT-Drucker ist nicht verbunden.")
        if not printer:
            raise HomeAssistantError("In den Integrationseinstellungen ist kein NIIMBOT-Drucker gewählt.")
    try:
        png = await client.render_spool_label(spool_id, template=DEFAULT_LABEL_TEMPLATE, dpi=DEFAULT_LABEL_DPI)
    except BamBuddyApiError as err:
        raise HomeAssistantError(str(err)) from err
    width, height = png_dimensions(png)
    png_uri = _encode_png_data_uri(png)
    payload = [{"type": "dlimg", "x": 0, "y": 0, "url": png_uri, "xsize": width, "ysize": height, "mode": "contain"}]
    if action == "preview":
        runtime = hass.data.get(f"{DOMAIN}_runtime", {}).get(entry.entry_id)
        if runtime is None or runtime.get("preview_entity") is None:
            raise HomeAssistantError("Die Vorschau-Image-Entity ist noch nicht verfügbar.")
        runtime["preview_entity"].set_image(png)
    action_key = CONF_PREVIEW_ACTION if action == "preview" else CONF_PRINT_ACTION
    sequence = entry.options.get(action_key, entry.data.get(action_key, []))
    if not sequence:
        raise HomeAssistantError(f"Bitte zuerst die Aktion '{'Vorschau' if action == 'preview' else 'Drucken'}' in den Integrationseinstellungen konfigurieren.")
    variables = {
        "spool_id": spool_id,
        "printer_entity": printer or "",
        "printer_image_entity": entry.options.get("printer_image_entity") or entry.data.get("printer_image_entity", ""),
        "png_data_uri": png_uri,
        "payload": payload,
        "width": width,
        "height": height,
        "copies": 1,
    }
    runner = Script(hass, sequence, f"Spool Label Print {action}", DOMAIN)
    await runner.async_run(variables=variables)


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

    async def handle_preview(call: ServiceCall) -> None:
        await _async_preview_selected(hass)

    async def handle_print_selected(call: ServiceCall) -> None:
        await _async_print_selected(hass)

    hass.services.async_register(DOMAIN, "preview", handle_preview)
    hass.services.async_register(DOMAIN, "print", handle_print_selected)
