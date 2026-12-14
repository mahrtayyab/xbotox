import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest
import wreq

from xbotox import DEFAULT_INDICES, Indices, IndicesError, SignerNotFoundError, XBotox

pytestmark = pytest.mark.asyncio

PAGE = '<meta name="twitter-site-verification" content="' + "A" * 64 + '">' + "".join(
    f'<svg id="loading-x-anim-{i}"><path d="dummy"/></svg>' for i in range(4)
)
ENTRY = "https://abs.twimg.com/x-web/x-web/entry-client-test.js"


class MemorySession:
    def __init__(self, documents):
        self.documents = documents
        self.requests = []
        self.active = self.peak = 0

    async def get(self, url, **kwargs):
        name = url.rsplit("/", 1)[-1]
        self.requests.append(name)
        self.active += 1
        self.peak = max(self.peak, self.active)
        await asyncio.sleep(0)  # Let requests in the same batch overlap.
        self.active -= 1
        document = self.documents.get(name)
        if isinstance(document, Exception):
            raise document
        response = Mock()
        response.status.as_int.return_value = 200 if name in self.documents else 404
        response.text = AsyncMock(return_value=document)
        return response


def session_with_chunks():
    names = ["styles.css", "1.js", "1.js", "2.js", "3.js", "4.js", "5.js", "6.js", "7.js"]
    return MemorySession({
        "": PAGE + ENTRY,
        "entry-client-test.js": 'import {a as b} from "./wrapper.js";getClientTransactionId:(e,t)=>b(e,t)',
        "wrapper.js": f"m.f||(m.f={json.dumps(names)}))",
        "1.js": "unrelated",
        # 2.js deliberately returns HTTP 404. It still counts towards the budget.
        "3.js": "unrelated",
        "4.js": "unrelated",
        "5.js": "unrelated",
        "6.js": "16829244 (e[1],16) (e[2],16) (e[3],16)",
    })


async def test_follows_static_wrapper_imports_outside_manifest():
    # Newer builds put the signer behind a literal import, not the lazy manifest.
    session = MemorySession({
        "": PAGE + ENTRY,
        "entry-client-test.js": 'import {a as b} from "./wrapper.js";getClientTransactionId:(e,t)=>b(e,t)',
        "wrapper.js": 'import "./signer.js";m.f||(m.f=["unrelated.js"]))',
        "unrelated.js": "unrelated",
        "signer.js": "16829244 (e[7],16) (e[5],16) (e[9],16)",
    })
    client = await XBotox.from_url(session=session, fallback=False)
    assert client.indices == Indices(row=7, frame_time=(5, 9))
    assert "signer.js" in session.requests


async def test_strict_mode_raises_and_fallback_warns():
    session = MemorySession({"": PAGE})
    with pytest.raises(SignerNotFoundError):
        await XBotox.from_url(session=session, fallback=False)
    with pytest.warns(UserWarning, match="DEFAULT_INDICES"):
        client = await XBotox.from_url(session=session)
    assert client.indices == DEFAULT_INDICES


async def test_discovery_timeout_respects_fallback():
    session = session_with_chunks()
    session.documents["entry-client-test.js"] = wreq.TimeoutError("timed out")
    with pytest.raises(SignerNotFoundError, match="timed out"):
        await XBotox.from_url(session=session, fallback=False)
    with pytest.warns(UserWarning, match="timed out"):
        client = await XBotox.from_url(session=session)
    assert client.indices == DEFAULT_INDICES


async def test_fallback_does_not_hide_programming_errors():
    session = session_with_chunks()
    session.documents["1.js"] = RuntimeError("unexpected error")
    with pytest.raises(RuntimeError, match="unexpected error"):
        await XBotox.from_url(session=session)


async def test_preserves_extraction_error_for_invalid_signer():
    session = session_with_chunks()
    session.documents["wrapper.js"] = "16829244"
    with pytest.raises(IndicesError):
        await XBotox.from_url(session=session, fallback=False)


@pytest.mark.parametrize("options", [{"follow": False}, {"max_chunks": 0}])
async def test_can_disable_subrequests(options):
    session = session_with_chunks()
    with pytest.raises(SignerNotFoundError):
        await XBotox.from_url(session=session, fallback=False, **options)
    assert session.requests == ["", "entry-client-test.js", "wrapper.js"]


async def test_chunk_limit_includes_failed_requests_and_clips_last_batch():
    session = session_with_chunks()
    with pytest.raises(SignerNotFoundError):
        await XBotox.from_url(session=session, fallback=False, max_chunks=3, batch_size=2)
    assert session.requests[3:] == ["1.js", "2.js", "3.js"]


async def test_batch_size_and_stop_after_successful_batch():
    session = session_with_chunks()
    client = await XBotox.from_url(session=session, fallback=False, batch_size=2)
    assert client.indices == Indices(row=1, frame_time=(2, 3))
    assert session.peak == 2
    assert session.requests[3:] == [f"{i}.js" for i in range(1, 7)]


@pytest.mark.parametrize("options", [{"max_chunks": -1}, {"batch_size": 0}])
async def test_invalid_limits_are_not_treated_as_discovery_failures(options):
    with pytest.raises(ValueError):
        await XBotox.from_url(session=session_with_chunks(), **options)
