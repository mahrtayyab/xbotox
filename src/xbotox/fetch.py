from __future__ import annotations
import datetime
from typing import Any, Mapping, Optional
import wreq

from .exceptions import PageKeyError
from .models import PageKeys

#: Default UA - x.com returns a different document to unfamiliar clients.
DEFAULT_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"

DEFAULT_HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "accept-language": "en-US,en;q=0.9",
}

# wreq exposes separate exception classes without a common transport base.
_TRANSPORT_ERRORS = (
    OSError,
    wreq.BodyError,
    wreq.ConnectionError,
    wreq.ConnectionResetError,
    wreq.DecodingError,
    wreq.ProxyConnectionError,
    wreq.RedirectError,
    wreq.RequestError,
    wreq.StatusError,
    wreq.TimeoutError,
    wreq.TlsError,
)


def default_client(*, timeout: float = 30.0, headers: Optional[Mapping[str, str]] = None) -> wreq.Client:
    """A browser-emulating client; reuse one across the whole signer chain."""
    merged = dict(DEFAULT_HEADERS)
    merged.update(headers or {})
    return wreq.Client(
        emulation=wreq.Emulation.Chrome154,
        headers=merged,
        timeout=datetime.timedelta(seconds=timeout),
    )


async def fetch_html(
    url: str = "https://x.com/",
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 30.0,
    session: Optional[wreq.Client] = None,
) -> str:
    """Return the HTML body of ``url``."""
    merged = dict(DEFAULT_HEADERS)
    merged.update(headers or {})
    session = session or default_client(timeout=timeout, headers=merged)
    response = await session.get(url, headers=merged)
    status = response.status.as_int()
    if status >= 400:
        raise PageKeyError(f"GET {url} returned HTTP {status}")
    return await response.text()


async def fetch_keys(
    url: str = "https://x.com/",
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 30.0,
    session: Any = None,
) -> PageKeys:
    """Download ``url`` and extract :class:`PageKeys` from it."""
    return PageKeys.from_html(
        await fetch_html(url, headers=headers, timeout=timeout, session=session)
    )
