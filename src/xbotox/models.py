import base64
from dataclasses import dataclass
from typing import Tuple, Optional, List, Sequence
from .constants import META_RE, META_RE_ALT, KEY_SIZE, _SVG_FRAME_RE, _PATH_D_RE, _ID_RE, _ANY_D_RE
from .exceptions import PageKeyError

def _frames_from_scoped_markup(html: str) -> List[Optional[str]]:
    """Preferred strategy: parse each frame inside its own element."""
    frames: List[Optional[str]] = [None] * 4
    for match in _SVG_FRAME_RE.finditer(html):
        paths = _PATH_D_RE.findall(match.group(2))
        if paths:
            frames[int(match.group(1))] = paths[-1]
    return frames


def _frames_from_slices(html: str) -> List[Optional[str]]:
    """Fallback: slice the document at each ``loading-x-anim-N`` anchor.

    Handles markup we cannot scope by a closing tag (e.g. a ``<div>`` wrapper with
    arbitrarily nested children), which is the shape the old webpack client used.
    """
    anchors = [m for m in _ID_RE.finditer(html)]
    frames: List[Optional[str]] = [None] * 4
    for i, anchor in enumerate(anchors):
        end = anchors[i + 1].start() if i + 1 < len(anchors) else len(html)
        segment = html[anchor.start():end]
        paths = _ANY_D_RE.findall(segment)
        if paths:
            frames[int(anchor.group(1))] = paths[-1]
    return frames


def frames_from_html(html: str) -> Tuple[str, ...]:
    """Return the four animated ``d`` attributes in frame-number order."""
    frames = _frames_from_scoped_markup(html)
    if any(f is None for f in frames):
        fallback = _frames_from_slices(html)
        frames = [cur or alt for cur, alt in zip(frames, fallback)]
    if any(f is None for f in frames):
        missing = [str(i) for i, f in enumerate(frames) if f is None]
        raise PageKeyError(f"could not find loading-x-anim frame(s) {', '.join(missing)} in the document. x.com only ships them in the browser-targeted HTML; a plain HTTP fetch often returns a shell without them - load the page in a real browser and reuse that HTML.")
    return tuple(frames)  # type: ignore[return-value]


def frames_from_svgs(svg_markup: Sequence[str]) -> Tuple[str, ...]:
    """Return the four animated ``d`` attributes from a list of SVG outerHTML strings."""
    frames: List[Optional[str]] = [None] * 4
    for markup in svg_markup:
        ident = _ID_RE.search(markup)
        paths = _PATH_D_RE.findall(markup) or _ANY_D_RE.findall(markup)
        if ident and paths:
            frames[int(ident.group(1))] = paths[-1]
    if any(f is None for f in frames):
        raise PageKeyError(f"expected 4 loading-x-anim SVGs, got {len(svg_markup)} usable element(s)")
    return tuple(frames)  # type: ignore[return-value]

@dataclass(frozen=True)
class PageKeys:
    """Everything a token needs that comes from the page.

    Attributes:
        key_b64: The raw ``twitter-site-verification`` meta value (base64, no padding
            issues - ``key_bytes`` pads it before decoding).
        frames: The four animated SVG ``d`` attributes, indexed by frame number.
    """

    key_b64: str
    frames: Tuple[str, ...]

    @classmethod
    def from_html(cls, html: str) -> "PageKeys":
        """Parse a full x.com document.

        Raises:
            PageKeyError: if the meta tag or any of the four frames is missing.
        """
        match = META_RE.search(html) or META_RE_ALT.search(html)
        if not match:
            raise PageKeyError(
                'no <meta name="twitter-site-verification"> tag: this does not look '
                "like an x.com/twitter.com document, or X changed the markup"
            )
        return cls(key_b64=match.group(1), frames=frames_from_html(html))

    @classmethod
    def from_svgs(cls, site_verification: str, svg_markup: Sequence[str]) -> "PageKeys":
        """Build keys from a bare meta value plus four SVG elements (e.g. from a DOM dump)."""
        return cls(key_b64=site_verification, frames=frames_from_svgs(svg_markup))

    @property
    def key_bytes(self) -> List[int]:
        """The site-verification key, base64-decoded to 48 bytes."""
        padded = self.key_b64 + "=" * ((4 - len(self.key_b64) % 4) % 4)
        raw = base64.b64decode(padded)
        if len(raw) < KEY_SIZE:
            raise PageKeyError(
                f"site key decoded to {len(raw)} bytes, expected {KEY_SIZE}; the "
                "meta tag is truncated or was not the one X served"
            )
        return list(raw)

    def __repr__(self) -> str:
        return f"PageKeys(key_b64={self.key_b64[:8] + '...'!r}, frames=({len(self.frames)} frames))"

@dataclass(frozen=True)
class TransactionTarget:
    """What the client will actually sign for a given URL.

    Attributes:
        url: The URL that was resolved.
        host: Its hostname.
        path: The pathname that goes into the SHA-256 preimage (never includes a
            query string).
        method: The method that goes into the preimage.
        allowlisted: Whether the client would attach the header at all.
        special_case: ``"jf.x.com"`` when the fixed ``PATCH jf`` pair was substituted.
    """

    url: str
    host: str
    path: str
    method: str
    allowlisted: bool
    special_case: Optional[str] = None

    def __str__(self) -> str:  # handy in logs / debugging
        base = f"{self.method} {self.path}"
        if self.special_case:
            return f"{base}  # fixed pair used for every {self.special_case} request"
        return base