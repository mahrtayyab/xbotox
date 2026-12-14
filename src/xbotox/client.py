import hashlib
import os
import warnings
from typing import Optional

from .fetch import DEFAULT_HEADERS, _TRANSPORT_ERRORS, default_client
from .exceptions import HostNotAllowlistedError, IndicesError, SignerNotFoundError
from .models import PageKeys, TransactionTarget
from .animate import animation_key as _animation_key
from .indices import (
    DEFAULT_INDICES,
    Indices,
    extract_indices_dynamic,
)
from .utils import resolve_target, current_time, make_preimage, encode_token


class TransactionGenerator:
    def __init__(self, keys: PageKeys, indices: Indices = DEFAULT_INDICES):
        self._keys = keys
        self._indices = indices
        self._anim_key: Optional[str] = None

    @classmethod
    def from_html(cls, html: str, indices: Indices = DEFAULT_INDICES) -> "TransactionGenerator":
        """Build from an x.com page document (offline; uses given/default indices)."""
        return cls(PageKeys.from_html(html), indices=indices)

    @classmethod
    async def from_url(
        cls,
        url: str = "https://x.com/",
        *,
        session=None,
        fallback: bool = True,
        follow: bool = True,
        max_chunks: int = 60,
        batch_size: int = 60,
    ) -> "TransactionGenerator":
        """Fetch the page AND the signer chunk, recovering indices dynamically.

        Args:
            url: Page to load (must carry the meta key + animation frames).
            session: Optional shared ``wreq.Client``.
            fallback: If True, fall back to ``DEFAULT_INDICES`` when extraction
                fails (with a warning). If False, raise — the maintainable mode.
            follow: Follow the signer's sub-imports if the indices aren't inline.
            max_chunks: Maximum number of additional JavaScript chunks to request.
            batch_size: Maximum number of those requests to run concurrently.
        """

        session = session or default_client()

        async def get(u: str) -> str:
            try:
                r = await session.get(u, headers=DEFAULT_HEADERS)
                status = r.status.as_int()
                if status >= 400:
                    raise SignerNotFoundError(f"GET {u} returned HTTP {status}")
                return await r.text()
            except _TRANSPORT_ERRORS as exc:
                raise SignerNotFoundError(f"GET {u} failed: {exc}") from exc

        html = await get(url)
        keys = PageKeys.from_html(html)
        try:
            indices = await extract_indices_dynamic(
                html, get, follow=follow, max_chunks=max_chunks, batch_size=batch_size
            )
        except (SignerNotFoundError, IndicesError) as exc:
            if not fallback:
                raise
            warnings.warn(
                f"xbotox: dynamic index extraction failed ({exc}); using DEFAULT_INDICES (build-specific)",
                stacklevel=2,
            )
            indices = DEFAULT_INDICES
        return cls(keys, indices=indices)

    @property
    def keys(self) -> PageKeys:
        return self._keys

    @property
    def indices(self) -> Indices:
        return self._indices

    @property
    def animation_key(self) -> str:
        """The cached animation-salt for this page's keys."""
        if self._anim_key is None:
            self._anim_key = _animation_key(self._keys.key_bytes, self._keys.frames, self._indices)
        return self._anim_key

    @staticmethod
    def may_sign(url: str) -> bool:
        """Whether the client would attach a token to this URL at all."""
        return resolve_target(url).allowlisted

    @staticmethod
    def resolve(url: str, method: str = "GET") -> TransactionTarget:
        """Show what would be signed for ``url``."""
        return resolve_target(url, method)

    async def generate_token(self, url: str, method: str = "GET") -> str:
        """Return the ``x-client-transaction-id`` value for ``url``.

        Raises:
            HostNotAllowlistedError: if the client would not sign this host. Use
                :meth:`may_sign` to check first, or :meth:`_generate` to sign
                anything explicitly.
        """
        target = resolve_target(url, method)
        if not target.allowlisted:
            raise HostNotAllowlistedError(
                f"{target.host or '(no host)'} is not signed by the web client; expected one of jf/grok/api/mobile.(twitter|x).com"
            )
        return await self._generate(target.method, target.path)

    async def _generate(self, method: str, path: str) -> str:
        time_now = current_time()
        rand = os.urandom(1)[0]
        key_bytes = self._keys.key_bytes
        digest = hashlib.sha256(
            make_preimage(method.upper(), path, time_now, self.animation_key).encode()
        ).digest()
        return encode_token(key_bytes, time_now, digest[:16], rand)

    def __repr__(self) -> str:
        return f"TransactionGenerator({self._keys!r}, indices={self._indices!r})"
