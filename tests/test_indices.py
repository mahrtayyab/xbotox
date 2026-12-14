"""Indices extraction must work for both real X frontend builds.

The two bundles use different minification styles but the same construction:

    row          = key_bytes[<a>] % 16
    frame_time   = key_bytes[<b>] % 16 * key_bytes[<c>] % 16 * key_bytes[<d>] % 16

* x-web (logged-out, Vite)          -> ``(t[24],16), (t[8],16) ...``
* responsive-web (logged-in, Webpack) -> ``(n[24], 16), (n[25], 16) ...``

These literals were taken from real bundles; keep them in sync if the shape
changes, they are the guard against the regex silently matching the wrong thing.
"""
from __future__ import annotations

import pytest

from xbotox.indices import (
    Indices,
    _has_signer_markers,
    _is_signer,
    extract_indices,
)


X_WEB_SIGNER = (
    "var x=0x644f6370;"
    "var[a,b]=[d(t[24],16),d(t[8],16)*d(t[3],16)*d(t[14],16)];"
)

RESPONSIVE_SIGNER = (
    "var p=0x644f6370;"
    "let[c,f]=[d[r(265,'H4Le')](n[24], 16),"
    "d[r(286,e)](d[r(310,'OBiL')](d[r(208,'Mt[4')](n[25], 16),"
    "d[u(544,626,464,679,'7if7')](n[37], 16)),d[r(299,'yhoN')](n[43], 16))];"
)


@pytest.mark.parametrize(
    ("signer", "expected"),
    [
        (X_WEB_SIGNER, Indices(row=24, frame_time=(8, 3, 14))),
        (RESPONSIVE_SIGNER, Indices(row=24, frame_time=(25, 37, 43))),
    ],
    ids=["x-web", "responsive-web"],
)
def test_extracts_build_specific_indices(signer: str, expected: Indices) -> None:
    assert extract_indices(signer) == expected


def test_both_builds_share_row_but_differ_in_frame_time() -> None:
    """Row happens to be 24 in both; frame_time offsets are build-specific.

    This is exactly why a hard-coded DEFAULT_INDICES cannot be trusted: the
    same row value hides a different frame_time tuple.
    """
    x_web = extract_indices(X_WEB_SIGNER)
    responsive = extract_indices(RESPONSIVE_SIGNER)
    assert x_web.row == responsive.row == 24
    assert x_web.frame_time != responsive.frame_time


@pytest.mark.parametrize(
    "signer", [X_WEB_SIGNER, RESPONSIVE_SIGNER], ids=["x-web", "responsive-web"]
)
def test_is_signer_accepts_real_signer(signer: str) -> None:
    assert _is_signer(signer) is True


def test_is_signer_rejects_wrapper_decoy() -> None:
    """The wrapper carries marker-like strings but never derives the key.

    A naive ``any(marker in text)`` check returns True here, which makes the
    paging loop stop on the wrong chunk and report "No Signer JS found".
    """
    decoy = (
        "var k=`loading-x-anim-svgs`;"
        "i.set(`x-client-transaction-id`,r);"
        "var b=n.toString(16);"
        "var c=(e/6e4).toFixed(2)"
    )
    assert _is_signer(decoy) is False
    assert _has_signer_markers(decoy) is False


def test_marker_without_indices_is_not_a_signer_but_still_reported() -> None:
    """Markers present, indices absent: not a signer, yet worth an IndicesError.

    ``_has_signer_markers`` stays permissive so the caller can surface the
    specific "couldn't get KEY_BYTE indices" error instead of a generic miss.
    """
    text = "var a=0x644f6370,x=n.toString(16)"
    assert _is_signer(text) is False
    assert _has_signer_markers(text) is True


def test_is_signer_requires_two_weak_signals() -> None:
    """One incidental weak signal alone must not qualify as a signer."""
    single = "var z=n.toString(16)" + ";(q[1],16)(q[2],16)"
    assert _is_signer(single) is False
    two = "var z=n.toString(16),w=(y/1e3).toFixed(2);(q[1],16)(q[2],16)"
    assert _is_signer(two) is True
