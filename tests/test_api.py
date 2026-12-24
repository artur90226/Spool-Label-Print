import importlib.util
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

API_PATH = (
    Path(__file__).parents[1]
    / "custom_components"
    / "spool_label_print"
    / "api.py"
)
SPEC = importlib.util.spec_from_file_location("spool_label_print_api", API_PATH)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)

BamBuddyApiError = api.BamBuddyApiError
BamBuddyAuthError = api.BamBuddyAuthError
BamBuddyClient = api.BamBuddyClient
png_dimensions = api.png_dimensions
validate_base_url = api.validate_base_url


class ResponseContext:
    def __init__(self, response):
        self.response = response

    async def __aenter__(self):
        return self.response

    async def __aexit__(self, *args):
        return None


def make_png(width=320, height=240):
    return (
        b"\x89PNG\r\n\x1a\n"
        + b"\x00\x00\x00\x0dIHDR"
        + width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
        + b"\x08\x02\x00\x00\x00"
    )


def test_validate_base_url():
    assert validate_base_url(" http://example.invalid:8000/ ") == "http://example.invalid:8000"
    with pytest.raises(ValueError):
        validate_base_url("file:///etc/passwd")
    with pytest.raises(ValueError):
        validate_base_url("http://user:password@example.invalid")


def test_png_dimensions():
    assert png_dimensions(make_png()) == (320, 240)
    with pytest.raises(BamBuddyApiError):
        png_dimensions(b"not a png")


@pytest.mark.asyncio
async def test_get_spools_uses_bambuddy_api_key_header():
    response = MagicMock()
    response.status = 200
    response.json = AsyncMock(return_value=[{"id": 12, "material": "PLA"}])
    response.raise_for_status = MagicMock()

    session = MagicMock()
    session.get.return_value = ResponseContext(response)
    client = BamBuddyClient("http://example.invalid:8000", "test-key", session)

    assert await client.get_spools() == [{"id": 12, "material": "PLA"}]
    args, kwargs = session.get.call_args
    assert args[0].endswith("/api/v1/inventory/spools")
    assert kwargs["headers"]["X-API-Key"] == "test-key"


@pytest.mark.asyncio
async def test_get_spools_rejects_bad_api_key():
    response = MagicMock()
    response.status = 401
    session = MagicMock()
    session.get.return_value = ResponseContext(response)
    client = BamBuddyClient("http://example.invalid:8000", "wrong", session)

    with pytest.raises(BamBuddyAuthError):
        await client.get_spools()


@pytest.mark.asyncio
async def test_render_spool_label_posts_supported_bambuddy_request():
    response = MagicMock()
    response.status = 200
    response.headers = {"Content-Type": "image/png"}
    response.read = AsyncMock(return_value=make_png())
    session = MagicMock()
    session.post.return_value = ResponseContext(response)
    client = BamBuddyClient("http://example.invalid:8000", "test-key", session)

    assert await client.render_spool_label(12) == make_png()
    args, kwargs = session.post.call_args
    assert args[0].endswith("/api/v1/inventory/labels")
    assert kwargs["json"] == {
        "spool_ids": [12],
        "template": "box_40x30",
        "format": "png",
        "dpi": 203,
        "monochrome": True,
    }
    assert kwargs["headers"]["X-API-Key"] == "test-key"
