"""Dynamic recovery of the build-specific KEY_BYTE indices.

Supports both X frontend builds:
- x-web (logged-out): Vite-based, signer reached via entry script → wrapper → __vite__mapDeps
- responsive-web (logged-in): Webpack-based, signer is ondemand.s.*.js

The indices live in the signer JS, not the HTML, and change between builds.
This module resolves them at runtime instead of hardcoding them.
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
    """Build-specific KEY_BYTE indices for the animation key derivation."""
    row: int
    frame_time: Tuple[int, ...]
    frame: int = 5  # key_bytes[5] % 4 selects the SVG


# Fallback defaults, used only when dynamic extraction fails.
# Verified against live bundles: both the x-web (logged-out) and responsive-web
# (logged-in) signers use row 24; only the frame_time offsets differ between
# them, which is why dynamic extraction is preferred and this is a last resort.
DEFAULT_INDICES = Indices(row=24, frame_time=(8, 3, 14))

# Matches both builds seen in the wild:
#   x-web          (t[24],16)  (t[8],16)  (t[3],16)  (t[14],16)
#   responsive-web (n[24], 16) (n[25], 16) (n[37], 16) (n[43], 16)
# \w{1,2} is required: responsive-web minifies to two-char identifiers.
INDICES_REGEX = re.compile(r"\(\w{1,2}\[(\d{1,2})\],\s*16\)")

# Signer detection markers (epoch catches 1682924400 minified as 16829244e2)
_SIGNER_MARKERS = ("16829244", "obfiowerehiring", "0x644f6370", "16829244e2")

# Entry script patterns for both builds
_ENTRY_URL_PATTERNS = [
    # x-web build (logged-out)
    re.compile(r"https://abs\.twimg\.com/x-web/x-web/entry-client-[\w-]+\.js"),
    # responsive-web build (logged-in)
    re.compile(r"https://abs\.twimg\.com/responsive-web/client-web/main\.[\w]+\.js"),
]

# getClientTransactionId wiring (x-web only)
_TID_WIRING_RE = re.compile(
    r"getClientTransactionId:\s*\(\s*\w+\s*,\s*\w+\s*\)\s*=>\s*(\w+)\s*\("
)

# ondemand.s patterns (responsive-web)
# Fixed: allow optional spaces around colons to handle minifier variations
_ONDEMAND_CHUNK_RE = re.compile(r",\s*(\d+)\s*:\s*[\"']ondemand\.s[\"']")
_ONDEMAND_HASH_TEMPLATE = r",\s*{}\s*:\s*[\"']([0-9a-f]+)[\"']"

# Import patterns
_IMPORT_RE = re.compile(r"""(?:\bfrom|\bimport)\s*\(?\s*["'`]([^"'`]+\.js)["'`]""")
# Dynamic imports: import(`./Dj_d-P6v.js`).then(...) — how the wrapper actually
# lazy-loads the signer. Kept separate because these targets must be fetched
# BEFORE the ~1.5k manifest entries, not after them.
_DYNAMIC_IMPORT_RE = re.compile(r"""\bimport\s*\(\s*[`"']([^`"']+\.js)[`"']""")
_MAPDEPS_RE = re.compile(r"m\.f\|\|\(m\.f=(\[.*?\])\)\)", re.S)

_BUILD_ROOTS = {
    "x-web": "https://abs.twimg.com/x-web/x-web/",
    "responsive-web": "https://abs.twimg.com/responsive-web/client-web/",
}


def extract_indices(sign_text: str) -> Indices:
    """Extract KEY_BYTE indices from signer source text."""
    idx = [int(m) for m in INDICES_REGEX.findall(sign_text)]
    if len(idx) < 2:
        raise IndicesError("Couldn't get KEY_BYTE indices — update INDICES_REGEX")
    return Indices(row=idx[0], frame_time=tuple(idx[1:]))


def _has_signer_markers(text: str) -> bool:
    """True if ``text`` carries any signer-only marker (cheap, permissive).

    Kept separate from :func:`_is_signer` so that a chunk which *does* look like
    a signer but whose indices cannot be parsed still raises ``IndicesError``
    (the useful message) instead of being silently skipped as a non-signer.
    """
    return any(mk in text for mk in _SIGNER_MARKERS)


def _is_signer(text: str) -> bool:
    """Check whether ``text`` is the signer chunk (the one that builds the token).

    A bare marker substring is not enough. The markers live in *several* chunks:
    the wrapper carries ``loading-x-anim`` and ``x-client-transaction-id`` strings
    without ever deriving the animation key, and some builds omit ``0x644f6370``
    entirely. So the check is structural: the signer must contain the KEY_BYTE
    index expressions AND at least one independent signer-only signal.

    Returns True only when both conditions hold, which keeps the paging loop from
    stopping on a decoy chunk before the real signer is reached.
    """
    if not INDICES_REGEX.search(text):
        return False

    if _has_signer_markers(text):
        return True

    # Weaker but independent signals, scored so that a single incidental match
    # (e.g. an unrelated "toString(16)" in the emoji helper) is not enough.
    score = 0
    score += "toString(16)" in text
    score += "toFixed(2)" in text
    score += "substring(9)" in text
    score += "loading-x-anim" in text
    score += "obfiowerehiring" in text
    return score >= 2


def _detect_build(html: str) -> str:
    """Detect which build the HTML is from."""
    if "x-web/x-web" in html:
        return "x-web"
    return "responsive-web"


def _direct_refs(text: str, base: str):
    """Extract direct import references from text."""
    return {
        urljoin(base, m)
        for m in _IMPORT_RE.findall(text)
        if m.endswith(".js") and "abs.twimg.com" in urljoin(base, m)
    }


def _dynamic_refs(text: str, base: str):
    """Dynamic ``import(`./x.js`)`` targets, in source order.

    These are how the wrapper lazy-loads the signer. They are far fewer than the
    ``__vite__mapDeps`` manifest (the signer was entry 0 here, but ~1.5k in the
    manifest), so they must be probed first or the chunk budget is exhausted
    before the signer is ever requested.
    """
    out = []
    for m in _DYNAMIC_IMPORT_RE.findall(text):
        url = urljoin(base, m)
        if "abs.twimg.com" in url and url not in out:
            out.append(url)
    return out


def _mapdeps_ordered(text: str, build_root: str):
    """Extract lazy manifest entries in array order."""
    m = _MAPDEPS_RE.search(text)
    if not m:
        return []
    try:
        arr = json.loads(m.group(1))
    except Exception:
        return []
    return [urljoin(build_root, a) for a in arr if a.endswith(".js")]


def _find_ondemand_url(html: str) -> str | None:
    """Find ondemand.s URL from HTML (responsive-web build)."""
    chunk_match = _ONDEMAND_CHUNK_RE.search(html)
    if not chunk_match:
        return None

    chunk_id = chunk_match.group(1)
    # Format the string template first, then search
    hash_pattern = _ONDEMAND_HASH_TEMPLATE.format(re.escape(chunk_id))
    hash_match = re.search(hash_pattern, html)

    if not hash_match:
        return None

    hash_val = hash_match.group(1)
    return f"https://abs.twimg.com/responsive-web/client-web/ondemand.s.{hash_val}a.js"


def _is_missing_chunk(exc: BaseException) -> bool:
    """True for a chunk that simply isn't there (HTTP >= 400), not a transport failure.

    Probing a lazy manifest routinely hits 404s, so those are skipped. A timeout,
    TLS error or programming error must propagate instead.
    """
    return isinstance(exc, SignerNotFoundError) and "returned HTTP" in str(exc)


async def discover_signer_url(
    html: str, get: Callable[[str], Awaitable[str]]
) -> str:
    """Resolve the signer chunk URL from the page HTML."""
    build = _detect_build(html)

    # Try entry script path first (x-web build)
    for pattern in _ENTRY_URL_PATTERNS:
        m = pattern.search(html)
        if m:
            entry_url = m.group(0)
            try:
                entry_text = await get(entry_url)
            except SignerNotFoundError as exc:
                # A 404 on the entry script is survivable (fall back to the
                # ondemand chunk), but a transport failure is not: surfacing it
                # keeps the original reason ("timed out", reset, ...) visible
                # instead of collapsing every failure into "not found".
                if "failed:" in str(exc):
                    raise
                continue
            except Exception:
                # Programming errors must not be swallowed here either.
                raise

            # Look for getClientTransactionId wiring (x-web only)
            w = _TID_WIRING_RE.search(entry_text)
            if w:
                fn = w.group(1)
                imp = re.search(
                    r"(\w+)\s+as\s+"
                    + re.escape(fn)
                    + r"\b[^}]*\}\s*from\s*[\"']([^\"']+)[\"']",
                    entry_text,
                )
                if imp:
                    return urljoin(entry_url, imp.group(2))

    # Fallback: ondemand.s (responsive-web build)
    ondemand_url = _find_ondemand_url(html)
    if ondemand_url:
        return ondemand_url

    raise SignerNotFoundError("Couldn't locate the signer chunk")


async def extract_indices_dynamic(
    html: str,
    fetch_text: Callable[[str], Awaitable[str]],
    *,
    max_chunks: int = 64,
    batch_size: int = 10,
    follow: bool = True,
    **_,
) -> Indices:
    """Resolve the wrapper, then search its LAZY manifest first (signer lives there).

    For x-web: expands __vite__mapDeps manifest in array order.
    For responsive-web: fetches ondemand.s.*.js directly.
    """
    build = _detect_build(html)
    # Guard the paging loop: a non-positive step would never advance ``cursor``
    # and hang. Bad limits are a caller error, not a discovery failure, so they
    # are raised as ValueError and never swallowed by the fallback path.
    if max_chunks < 0:
        raise ValueError(f"max_chunks must be >= 0, got {max_chunks!r}")
    if batch_size < 1:
        raise ValueError(f"batch_size must be >= 1, got {batch_size!r}")
    signer_url = await discover_signer_url(html, fetch_text)
    signer_text = await fetch_text(signer_url)

    # An IndicesError here is remembered rather than discarded: if no later chunk
    # yields indices, the specific reason ("couldn't get KEY_BYTE indices") is a
    # far better error than the generic "No Signer JS found".
    extraction_error: IndicesError | None = None

    # Check if the signer itself contains the indices. A chunk that looks like a
    # signer (has the markers) but whose indices don't parse must still raise
    # IndicesError rather than be treated as a non-signer and skipped.
    if _is_signer(signer_text) or _has_signer_markers(signer_text):
        try:
            return extract_indices(signer_text)
        except IndicesError as exc:
            extraction_error = exc

    # ``follow=False`` and ``max_chunks=0`` both mean "don't fetch sub-chunks".
    if not follow or max_chunks <= 0:
        if extraction_error is not None:
            raise extraction_error
        raise SignerNotFoundError("No Signer JS found in X bundle")

    # For x-web build, expand the lazy manifest
    if build == "x-web":
        build_root = _BUILD_ROOTS["x-web"]
        # Order matters: dynamic imports first (the wrapper lazy-loads the signer
        # this way, usually within the first few entries), then the manifest, then
        # any remaining static refs. Without this the signer is ~entry 1517 of a
        # 1525-entry list and is never reached within ``max_chunks``.
        candidate_urls = list(
            dict.fromkeys(
                _dynamic_refs(signer_text, signer_url)
                + _mapdeps_ordered(signer_text, build_root)
                + sorted(_direct_refs(signer_text, signer_url))
            )
        )

        visited_urls: set[str] = {signer_url}
        # ``attempted`` counts every request made, including ones that 404, so a
        # dead chunk still consumes budget (matches the client's request budget).
        attempted = 0
        cursor = 0

        while cursor < len(candidate_urls) and attempted < max_chunks:
            room = max_chunks - attempted
            batch = candidate_urls[cursor : cursor + min(batch_size, room)]
            cursor += len(batch)
            if not batch:
                break
            batch_urls = [url for url in batch if url not in visited_urls]
            visited_urls.update(batch_urls)
            attempted += len(batch_urls)

            batch_texts = await asyncio.gather(
                *(fetch_text(url) for url in batch_urls),
                return_exceptions=True,
            )
            for text in batch_texts:
                if isinstance(text, Exception):
                    # A chunk that is simply missing is normal while probing the
                    # manifest. Anything else (transport failure, bug) is not.
                    if isinstance(text, IndicesError):
                        extraction_error = text
                        continue
                    if _is_missing_chunk(text):
                        continue
                    raise text
                # ``or _has_signer_markers`` keeps the "found a signer but its
                # indices don't parse" case visible as IndicesError instead of
                # letting it fall through to the generic "No Signer JS found".
                if _is_signer(text) or _has_signer_markers(text):
                    try:
                        return extract_indices(text)
                    except IndicesError as exc:
                        extraction_error = exc

    if extraction_error is not None:
        raise extraction_error
    raise SignerNotFoundError("No Signer JS found in X bundle")