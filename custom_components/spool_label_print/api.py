"""Asynchronous client for BamBuddy's inventory and label-rendering API."""

from __future__ import annotations

from urllib.parse import urlsplit

import aiohttp


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class BamBuddyApiError(Exception):
    """Raised when BamBuddy cannot be reached or returns invalid data."""


class BamBuddyAuthError(BamBuddyApiError):
    """Raised when the configured BamBuddy API key is rejected."""


def validate_base_url(base_url: str) -> str:
    """Validate and normalize a BamBuddy base URL without credentials."""
    value = base_url.strip().rstrip("/")
    parsed = urlsplit(value)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.netloc
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Enter a valid http:// or https:// BamBuddy base URL.")
    return value


def png_dimensions(raw: bytes) -> tuple[int, int]:
    """Return PNG dimensions after validating its signature and IHDR."""
    if len(raw) < 24 or not raw.startswith(PNG_SIGNATURE) or raw[12:16] != b"IHDR":
        raise BamBuddyApiError("BamBuddy did not return a valid PNG image.")
    width = int.from_bytes(raw[16:20], "big")
    height = int.from_bytes(raw[20:24], "big")
    if not width or not height:
        raise BamBuddyApiError("BamBuddy returned a PNG with invalid dimensions.")
    return width, height


class BamBuddyClient:
    """Minimal client for the supported BamBuddy REST endpoints."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        session: aiohttp.ClientSession,
    ) -> None:
        self.base_url = validate_base_url(base_url)
        self.api_key = api_key.strip()
        self.session = session

    @property
    def headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers

    async def get_spools(self) -> list[dict]:
        """Test the API key and retrieve the active inventory."""
        url = f"{self.base_url}/api/v1/inventory/spools"
        try:
            async with self.session.get(
                url,
                headers=self.headers,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as response:
                if response.status in (401, 403):
                    raise BamBuddyAuthError("BamBuddy rejected the API key.")
                response.raise_for_status()
                payload = await response.json(content_type=None)
        except BamBuddyApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise BamBuddyApiError("Cannot connect to BamBuddy.") from err

        if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
            raise BamBuddyApiError("BamBuddy returned an unexpected inventory response.")
        return payload

    async def render_spool_label(
        self,
        spool_id: int,
        *,
        template: str = "box_40x30",
        dpi: int = 203,
    ) -> bytes:
        """Ask BamBuddy's own label renderer for one spool as a PNG."""
        url = f"{self.base_url}/api/v1/inventory/labels"
        body = {
            "spool_ids": [spool_id],
            "template": template,
            "format": "png",
            "dpi": dpi,
            "monochrome": True,
        }
        try:
            async with self.session.post(
                url,
                headers={**self.headers, "Content-Type": "application/json", "Accept": "image/png"},
                json=body,
                timeout=aiohttp.ClientTimeout(total=60),
            ) as response:
                if response.status in (401, 403):
                    raise BamBuddyAuthError("BamBuddy rejected the API key or inventory permission.")
                if response.status >= 400:
                    detail = ""
                    try:
                        payload = await response.json(content_type=None)
                        detail = payload.get("detail", "") if isinstance(payload, dict) else ""
                    except (ValueError, aiohttp.ClientError):
                        pass
                    message = f"BamBuddy label export failed (HTTP {response.status})."
                    if detail:
                        message = f"{message} {str(detail)[:300]}"
                    raise BamBuddyApiError(message)
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
                if content_type != "image/png":
                    raise BamBuddyApiError(
                        f"BamBuddy returned {content_type or 'an unknown content type'}, not PNG."
                    )
                raw = await response.read()
        except BamBuddyApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise BamBuddyApiError("Could not download the BamBuddy label PNG.") from err

        if len(raw) > 8 * 1024 * 1024:
            raise BamBuddyApiError("The exported label is larger than the 8 MB safety limit.")
        png_dimensions(raw)
        return raw
