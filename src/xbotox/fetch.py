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


async def fetch_html(
    url: str = "https://x.com/",
    *,
    headers: Optional[Mapping[str, str]] = None,
    timeout: float = 30.0,
    session: wreq.Client = None,
) -> str:
    """Return the HTML body of ``url``.

    Args:
        url: Page to download. Must be an x.com/twitter.com page.
        headers: Extra/overriding request headers.
        timeout: Socket timeout in seconds.
        session: Optional ``wreq.Client`` object.
    """
    merged = dict(DEFAULT_HEADERS)
    merged.update(headers or {})

    if session is None:
        session = wreq.Client(
            emulation=wreq.Emulation.Chrome154,
            headers=merged,
            timeout=datetime.timedelta(seconds=timeout),
        )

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
    """Download ``url`` and extract :class:`~xclient_tid.PageKeys` from it.

    Raises:
        PageKeyError: if the document carries no usable key material.
    """
    return PageKeys.from_html(
        await fetch_html(url, headers=headers, timeout=timeout, session=session)
    )
