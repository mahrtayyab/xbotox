"""Dynamic recovery of the build-specific KEY_BYTE indices.

The signer (e.g. CN60iSQK.js) is a LAZY dependency of the wrapper chunk reached
via the entry script's getClientTransactionId wiring. It appears in the wrapper's
__vite__mapDeps manifest (not as a literal import), so we expand that manifest
first and detect the signer by the epoch constant (1682924400 -> "16829244").
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Awaitable, Callable, Tuple
from urllib.parse import urljoin

from .exceptions import IndicesError, SignerNotFoundError
from .constants import INDICES_REGEX, _SIGNER_MARKERS, _IMPORT_RE, _MAPDEPS_RE, _BUILD_ROOT, _ENTRY_URL_RE, \
    _TID_WIRING_RE, _ONDEMAND_RE, _ONDEMAND_HASH


@dataclass(frozen=True)
class Indices:
    row: int
    frame_time: Tuple[int, ...]
    frame: int = 5                      # key_bytes[5] % 4 selects the SVG

DEFAULT_INDICES = Indices(row=39, frame_time=(31, 19, 41))


def extract_indices(sign_text: str) -> Indices:
    idx = [int(m) for m in INDICES_REGEX.findall(sign_text)]
    if len(idx) < 2:
        raise IndicesError("Couldn't get KEY_BYTE indices , update INDICES_REGEX")
    return Indices(row=idx[0], frame_time=tuple(idx[1:]))


def _is_signer(text: str) -> bool:
    return any(mk in text for mk in _SIGNER_MARKERS)


def _direct_refs(text: str, base: str):
    return {u for u in (urljoin(base, m) for m in _IMPORT_RE.findall(text))
            if u.startswith("https://abs.twimg.com")}


def _mapdeps_ordered(text: str):
    """Lazy manifest entries IN ARRAY ORDER (the signer is typically [0])."""
    m = _MAPDEPS_RE.search(text)
    if not m:
        return []
    try:
        arr = json.loads(m.group(1))
    except Exception:
        return []
    return [urljoin(_BUILD_ROOT, a) for a in arr if a.endswith(".js")]


async def discover_signer_url(html: str, get: Callable[[str], Awaitable[str]]) -> str:
    m = _ENTRY_URL_RE.search(html)
    if m:
        entry_url = m.group(0)
        entry_text = await get(entry_url)
        w = _TID_WIRING_RE.search(entry_text)
        if w:
            fn = w.group(1)
            imp = re.search(
                r"(\w+) as " + re.escape(fn) + r"\b[^}]*\}from\s*[\"']([^\"']+)[\"']",
                entry_text,
            )
            if imp:
                return urljoin(entry_url, imp.group(2))
    mo = _ONDEMAND_RE.search(html)
    if mo:
        mh = re.search(_ONDEMAND_HASH.format(mo.group(1)), html)
        if mh:
            return f"https://abs.twimg.com/responsive-web/client-web/ondemand.s.{mh.group(1)}a.js"
    raise SignerNotFoundError("Couldn't locate the signer chunk")


async def extract_indices_dynamic(
    html: str,
    fetch_text: Callable[[str], Awaitable[str]],
    *,
    max_chunks: int = 64,
    batch_size: int = 10,
    **_,
) -> Indices:
    """Resolve the wrapper, then search its LAZY manifest first (signer lives there).

    The wrapper literal-imports dozens of route chunks; exploring those first
    exhausts the budget before reaching the manifest. So we expand mapDeps in
    array order, in concurrent batches, and stop at the first epoch-bearing chunk.
    """
    wrapper_url = await discover_signer_url(html, fetch_text)
    wrapper_text = await fetch_text(wrapper_url)
    if _is_signer(wrapper_text):
        try:
            return extract_indices(wrapper_text)
        except IndicesError:
            pass

    # lazy manifest FIRST (in order), then direct imports as a secondary source
    candidate_urls = list(dict.fromkeys(
        _mapdeps_ordered(wrapper_text) + sorted(_direct_refs(wrapper_text, wrapper_url))
    ))
    visited_urls: set[str] = {wrapper_url}
    fetched_count = 0
    cursor = 0

    while cursor < len(candidate_urls) and fetched_count < max_chunks:
        batch_urls = [
            url for url in candidate_urls[cursor:cursor + batch_size]
            if url not in visited_urls
        ]
        cursor += batch_size
        visited_urls.update(batch_urls)

        batch_texts = await asyncio.gather(
            *(fetch_text(url) for url in batch_urls),
            return_exceptions=True,
        )
        for url, text in zip(batch_urls, batch_texts):
            if isinstance(text, Exception):
                continue
            fetched_count += 1
            if _is_signer(text):
                try:
                    return extract_indices(text)
                except IndicesError:
                    pass

    raise IndicesError("Couldn't get KEY_BYTE indices from the signer or its imports")