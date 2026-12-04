import asyncio, base64, json, pathlib
import src.xbotox.client as client_mod
from src.xbotox import XBotox
from src.xbotox.indices import extract_indices

FIX = pathlib.Path(__file__).parent / "fixtures" / "browser.json"

def payload_of(tid: str) -> bytes:
    raw = base64.b64decode(tid + "=" * (-len(tid) % 4))
    return bytes(b ^ raw[0] for b in raw[1:])

def test_indices_extractable():
    f = json.loads(FIX.read_text())
    idx = extract_indices(f["signer_text"])
    assert len(idx.frame_time) >= 2          # regex still matches this build

def test_matches_browser_signer(monkeypatch):
    f = json.loads(FIX.read_text())
    expected = payload_of(f["browser_tid"])
    time_now = int.from_bytes(expected[48:52], "little")   # clock from the token itself
    monkeypatch.setattr(client_mod, "current_time", lambda: time_now)
    gen = XBotox.from_html(f["html"], indices=extract_indices(f["signer_text"]))
    tid = asyncio.run(gen._generate(f["method"], f["path"]))
    assert payload_of(tid) == expected, "animation_key/hash mismatch — check rounding or indices"