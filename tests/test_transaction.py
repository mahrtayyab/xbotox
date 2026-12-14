import asyncio
import base64
import json
import os
import pathlib
from unittest.mock import Mock

import pytest

import xbotox.client as client_mod
from xbotox import XBotox
from xbotox.constants import _ENTRY_URL_RE
from xbotox.fetch import fetch_html
from xbotox.indices import extract_indices

FIX = pathlib.Path(__file__).parent / "fixtures" / "browser.json"


@pytest.fixture(scope="module")
def browser():
    return json.loads(FIX.read_text(encoding="utf-8"))


def payload_of(tid: str) -> bytes:
    raw = base64.b64decode(tid + "=" * (-len(tid) % 4))
    return bytes(b ^ raw[0] for b in raw[1:])


def test_indices_extractable(browser):
    idx = extract_indices(browser["signer_text"])
    assert len(idx.frame_time) >= 2


def test_matches_browser_signer(monkeypatch, browser):
    expected = payload_of(browser["browser_tid"])
    time_now = int.from_bytes(expected[48:52], "little")  # clock from the token itself
    monkeypatch.setattr(client_mod, "current_time", lambda: time_now)
    gen = XBotox.from_html(browser["html"], indices=extract_indices(browser["signer_text"]))
    tid = asyncio.run(gen._generate(browser["method"], browser["path"]))
    assert payload_of(tid) == expected, "animation_key/hash mismatch — check rounding or indices"


@pytest.mark.asyncio
async def test_reuses_animation_key(monkeypatch, browser):
    compute = Mock(wraps=client_mod._animation_key)
    monkeypatch.setattr(client_mod, "_animation_key", compute)
    gen = XBotox.from_html(browser["html"], indices=extract_indices(browser["signer_text"]))
    for _ in range(2):
        await gen._generate(browser["method"], browser["path"])
    compute.assert_called_once()


@pytest.mark.skipif(
    os.getenv("XBOTOX_CHECK_ROLLOVER") != "true", reason="scheduled/manual public build check"
)
@pytest.mark.asyncio
async def test_public_frontend_build_matches_fixture(browser):
    recorded = _ENTRY_URL_RE.search(browser["html"])
    assert recorded, "The browser fixture has no frontend build identifier"
    current = _ENTRY_URL_RE.search(await fetch_html())
    assert current, "The public page has no recognizable frontend build identifier"
    assert current.group() == recorded.group(), (
        "The public frontend build changed. Check compatibility and refresh tests/fixtures/browser.json."
    )
