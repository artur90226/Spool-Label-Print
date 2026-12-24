from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.spool_label_print.api import BamBuddyApiError, BamBuddyClient


@pytest.mark.asyncio
async def test_get_spools_accepts_list():
    response = MagicMock()
    response.status = 200
    response.json = AsyncMock(return_value=[{"id": 12, "material": "PLA"}])
    response.raise_for_status = MagicMock()

    class Context:
        async def __aenter__(self):
            return response
        async def __aexit__(self, *args):
            return None

    session = MagicMock()
    session.get.return_value = Context()
    client = BamBuddyClient("http://bambuddy:8000", "secret", session)

    assert await client.get_spools() == [{"id": 12, "material": "PLA"}]


@pytest.mark.asyncio
async def test_get_spools_rejects_unexpected_shape():
    response = MagicMock()
    response.status = 200
    response.json = AsyncMock(return_value={"unexpected": True})
    response.raise_for_status = MagicMock()

    class Context:
        async def __aenter__(self):
            return response
        async def __aexit__(self, *args):
            return None

    session = MagicMock()
    session.get.return_value = Context()
    client = BamBuddyClient("http://bambuddy:8000", "secret", session)

    with pytest.raises(BamBuddyApiError):
        await client.get_spools()
