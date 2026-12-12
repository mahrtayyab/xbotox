"""Dynamic recovery of the build-specific KEY_BYTE indices.

Supports both builds:
- x-web (logged-out): Vite-based, signer reached via entry script → wrapper → __vite__mapDeps
- responsive-web (logged-in): Webpack-based, signer is ondemand.s.*.js
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Awaitable, Callable, Tuple
from urllib.parse import urljoin

from .exceptions import IndicesError, SignerNotFoundError


@dataclass(frozen=True)
class Indices:
    row: int
    frame_time: Tuple[int, ...]
    frame: int = 5  # key_bytes[5] % 4 selects the SVG


# Fallback defaults (update if both builds change simultaneously)
DEFAULT_INDICES = Indices(row=39, frame_time=(31, 19, 41))

# Matches (e[39],16) or (W[43],16) style index expressions
INDICES_REGEX = re.compile(r"\(\w{1,2}\[(\d{1,2})\],\s*16\)")

# Signer detection markers
_SIGNER_MARKERS = ("16829244", "obfiowerehiring")

# Entry script patterns
_ENTRY_URL_RE = re.compile(r"https://abs\.twimg\.com/x-web/x-web/entry-client-[\w-]+\.js")

# getClientTransactionId wiring (x-web only)
_TID_WIRING_RE = re.compile(r"getClientTransactionId:\s*\(\s*\w+\s*,\s*\w+\s*\)\s*=>\s*(\w+)\s*\(")

# ondemand.s patterns (responsive-web)
_ONDEMAND_CHUNK_RE = re.compile(r",\s*(\d+)\s*:\s*[\"']ondemand\.s[\"']")
_ONDEMAND_HASH_TEMPLATE = r",\s*{}\s*:\s*[\"']([0-9a-f]+)[\"']"

# Import patterns
_IMPORT_RE = re.compile(r"""(?:from|import\()\s*["'`]([^"'`]+\.js)["'`]""")
_MAPDEPS_RE = re.compile(r"m\.f\|\|\(m\.f=(\[.*?\])\)\)", re.S)


def extract_indices(sign_text: str) -> Indices:
    """Extract KEY_BYTE indices from signer source text."""
    idx = [int(m) for m in INDICES_REGEX.findall(sign_text)]
    if len(idx) < 2:
        raise IndicesError("Couldn't get KEY_BYTE indices — update INDICES_REGEX")
    return Indices(row=idx[0], frame_time=tuple(idx[1:]))


def _is_signer(text: str) -> bool:
    """Check if text contains signer markers."""
    return any(mk in text for mk in _SIGNER_MARKERS)


def _find_ondemand_url(html: str) -> str | None:
    """Find ondemand.s URL from HTML (responsive-web build)."""
    chunk_match = _ONDEMAND_CHUNK_RE.search(html)
    if not chunk_match:
        return None

    chunk_id = chunk_match.group(1)
    hash_pattern = _ONDEMAND_HASH_TEMPLATE.format(re.escape(chunk_id))
    hash_match = re.search(hash_pattern, html)

    if not hash_match:
        return None

    hash_val = hash_match.group(1)
    return f"https://abs.twimg.com/responsive-web/client-web/ondemand.s.{hash_val}a.js"


async def _extract_xweb_indices(
    html: str,
    fetch_text: Callable[[str], Awaitable[str]],
) -> Indices:
    """Extract indices from x-web build (logged-out).

    Flow: HTML → entry-client-*.js → wrapper (C5gQmDtZ.js) → __vite__mapDeps → signer
    """
    # 1. Find entry script
    entry_match = _ENTRY_URL_RE.search(html)
    if not entry_match:
        raise SignerNotFoundError("No x-web entry script found in HTML")

    entry_url = entry_match.group(0)

    # 2. Fetch entry and find getClientTransactionId wiring
    entry_text = await fetch_text(entry_url)
    wiring_match = _TID_WIRING_RE.search(entry_text)
    if not wiring_match:
        raise SignerNotFoundError("No getClientTransactionId wiring in entry script")

    fn = wiring_match.group(1)

    # 3. Resolve wrapper chunk (e.g., C5gQmDtZ.js)
    imp_match = re.search(
        r"(\w+)\s+as\s+" + re.escape(fn) + r"\b[^}]*\}\s*from\s*[\"']([^\"']+)[\"']",
        entry_text,
    )
    if not imp_match:
        raise SignerNotFoundError("Could not resolve wrapper chunk from entry")

    wrapper_url = urljoin(entry_url, imp_match.group(2))

    # 4. Fetch wrapper and extract __vite__mapDeps
    wrapper_text = await fetch_text(wrapper_url)

    # Check if wrapper itself is the signer
    if _is_signer(wrapper_text):
        try:
            return extract_indices(wrapper_text)
        except IndicesError:
            pass

    # 5. Parse __vite__mapDeps to find signer (typically at index 0)
    mapdeps_match = _MAPDEPS_RE.search(wrapper_text)
    if not mapdeps_match:
        raise SignerNotFoundError("No __vite__mapDeps manifest in wrapper")

    try:
        deps = json.loads(mapdeps_match.group(1))
    except Exception:
        raise SignerNotFoundError("Could not parse __vite__mapDeps manifest")

    # 6. Fetch signer chunks (try first few, signer is usually at index 0)
    build_root = "https://abs.twimg.com/x-web/x-web/"
    for dep_idx in range(min(5, len(deps))):
        dep = deps[dep_idx]
        if not dep.endswith(".js"):
            continue
        signer_url = urljoin(build_root, dep)
        try:
            signer_text = await fetch_text(signer_url)
            if _is_signer(signer_text):
                return extract_indices(signer_text)
        except Exception:
            continue

    raise SignerNotFoundError("Could not find signer chunk in __vite__mapDeps")


async def extract_indices_dynamic(
    html: str,
    fetch_text: Callable[[str], Awaitable[str]],
    *,
    max_chunks: int = 64,
    batch_size: int = 10,
    **_,
) -> Indices:
    """Resolve the signer and extract indices dynamically.

    Handles both builds:
    1. Try responsive-web (logged-in): ondemand.s.*.js
    2. Try x-web (logged-out): entry → wrapper → __vite__mapDeps → signer
    3. Fallback to DEFAULT_INDICES
    """
    # Try responsive-web first (simpler, single fetch)
    ondemand_url = _find_ondemand_url(html)
    if ondemand_url:
        try:
            signer_text = await fetch_text(ondemand_url)
            return extract_indices(signer_text)
        except Exception:
            pass

    # Try x-web (multi-step discovery)
    try:
        return await _extract_xweb_indices(html, fetch_text)
    except Exception:
        pass

    # Fallback
    return DEFAULT_INDICES