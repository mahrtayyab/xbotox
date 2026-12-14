import base64
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Tuple, Optional, List, Sequence

from .constants import META_RE, META_RE_ALT, KEY_SIZE, _FRAME_ID_RE
from .exceptions import PageKeyError

_FRAME_IDS = ("0", "1", "2", "3")


class _FrameParser(HTMLParser):
    """Collect paths only inside the element that owns the frame ID."""

    def __init__(self) -> None:
        super().__init__()
        self.frames: dict[str, str] = {}
        self._frame: str | None = None
        self._owner: str | None = None
        self._depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        match = _FRAME_ID_RE.fullmatch(attributes.get("id") or "")
        if match:
            frame = match.group(1)
            if frame not in _FRAME_IDS:
                raise PageKeyError(f"unexpected loading-x-anim frame {frame}; expected 0–3")
            if self._frame is not None:
                raise PageKeyError(f"frame {frame} is nested inside frame {self._frame}")
            self._frame, self._owner, self._depth = frame, tag, 1
        elif self._frame is not None:
            # The ID can be on the SVG itself or on a wrapper with nested divs.
            if tag == self._owner:
                self._depth += 1
            if tag == "path" and (path := attributes.get("d")):
                self.frames[self._frame] = path

    def handle_endtag(self, tag: str) -> None:
        if tag == self._owner:
            self._depth -= 1
            if self._depth == 0:
                self._frame = self._owner = None


def frames_from_html(html: str) -> Tuple[str, ...]:
    """Return the four animated ``d`` attributes in frame-number order."""
    parser = _FrameParser()
    parser.feed(html)
    parser.close()
    missing = [frame for frame in _FRAME_IDS if frame not in parser.frames]
    if missing:
        raise PageKeyError(f"could not find loading-x-anim frame(s) {', '.join(missing)} in the document")
    return tuple(parser.frames[frame] for frame in _FRAME_IDS)


def frames_from_svgs(svg_markup: Sequence[str]) -> Tuple[str, ...]:
    """Return the four animated ``d`` attributes from a list of SVG outerHTML strings."""
    return frames_from_html("".join(svg_markup))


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
        try:
            raw = base64.b64decode(padded, validate=True)
        except ValueError as exc:
            raise PageKeyError("site key is not valid base64") from exc
        if len(raw) != KEY_SIZE:
            raise PageKeyError(f"site key decoded to {len(raw)} bytes, expected {KEY_SIZE}")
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
