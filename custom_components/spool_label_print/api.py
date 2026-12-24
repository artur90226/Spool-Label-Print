"""Small asynchronous client for the BamBuddy inventory API."""

from __future__ import annotations

import aiohttp


class BamBuddyApiError(Exception):
    """Raised when BamBuddy cannot be reached or returns invalid data."""


class BamBuddyClient:
    def __init__(self, base_url: str, api_key: str, session: aiohttp.ClientSession):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.session = session

    async def get_spools(self) -> list[dict]:
        url = f"{self.base_url}/api/v1/inventory/spools"
        headers = {
            "X-API-Key": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        try:
            async with self.session.get(url, headers=headers, timeout=20) as response:
                if response.status in (401, 403):
                    raise BamBuddyApiError("BamBuddy API key rejected (401/403).")
                response.raise_for_status()
                payload = await response.json(content_type=None)
        except aiohttp.ClientError as err:
            raise BamBuddyApiError(f"Cannot connect to BamBuddy: {err}") from err
        except TimeoutError as err:
            raise BamBuddyApiError("BamBuddy request timed out.") from err

        if isinstance(payload, list):
            spools = payload
        elif isinstance(payload, dict):
            spools = payload.get("items", payload.get("spools"))
        else:
            spools = None

        if not isinstance(spools, list):
            raise BamBuddyApiError("Unexpected BamBuddy spool inventory response.")
        return [item for item in spools if isinstance(item, dict)]
