import hashlib
import os
from typing import Optional

from .exceptions import HostNotAllowlistedError
from .models import PageKeys, TransactionTarget
from .animate import animation_key as _animation_key
from .utils import resolve_target, current_time, make_preimage, encode_token


class TransactionGenerator:
    def __init__(self, keys: PageKeys):
        self._keys = keys
        self._anim_key: Optional[str] = None

    @classmethod
    def from_html(cls, html: str) -> "TransactionGenerator":
        """Build a generator straight from an x.com page document."""
        return cls(PageKeys.from_html(html))

    @property
    def keys(self) -> PageKeys:
        return self._keys

    @property
    def animation_key(self) -> str:
        """The cached animation-salt for this page's keys."""
        if self._anim_key is None:
            self._anim_key = _animation_key(self._keys.key_bytes, self._keys.frames)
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
            raise HostNotAllowlistedError(f"{target.host or '(no host)'} is not signed by the web client; expected one of jf/grok/api/mobile.(twitter|x).com")

        return await self._generate(target.method, target.path)

    async def _generate(self, method: str, path: str) -> str:
        time_now = current_time()
        rand = os.urandom(1)[0]

        key_bytes = self._keys.key_bytes
        anim_key = _animation_key(key_bytes, self._keys.frames)
        digest = hashlib.sha256(
            make_preimage(method.upper(), path, time_now, anim_key).encode()
        ).digest()
        return encode_token(key_bytes, time_now, digest[:16], rand)

    def __repr__(self) -> str:
        return f"TransactionGenerator({self._keys!r})"
