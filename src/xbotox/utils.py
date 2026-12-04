import base64

import math
from typing import Sequence
from urllib.parse import urlsplit
import time as _time
from .constants import _ALLOWED_RE, _EXCLUDED_RE, JF_HOST, JF_HOST_SUFFIX, \
    JF_PATH, JF_METHOD, EPOCH_SECONDS, KEYWORD, ADDITIONAL_RANDOM_NUMBER
from .exceptions import ClockError
from .models import TransactionTarget

def is_allowlisted(host: str) -> bool:
    """True if the browser client would attach the header to this hostname."""
    if not host:
        return False
    host = host.lower()
    return bool(_ALLOWED_RE.match(host)) and not _EXCLUDED_RE.match(host)

def resolve_target(url: str, method: str = "GET") -> TransactionTarget:
    """Map a real request onto the ``(method, path)`` pair the client signs."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    path = parts.path or "/"
    method = method.upper()

    if host == JF_HOST or host.endswith(JF_HOST_SUFFIX):
        return TransactionTarget(
            url=url, host=host, path=JF_PATH, method=JF_METHOD,
            allowlisted=True, special_case=JF_HOST,
        )

    # The client strips everything from '?' onwards before hashing; ``urlsplit``
    # already did that for us - only ever hash the pathname, never the full URL.
    signed_path = path.strip()
    return TransactionTarget(
        url=url, host=host, path=signed_path, method=method,
        allowlisted=is_allowlisted(host),
    )


def current_time() -> int:
    """Seconds since the token epoch (``floor((Date.now() - 1682924400000) / 1000)``)."""
    return math.floor(_time.time() - EPOCH_SECONDS)


def make_preimage(method: str, path: str, time_now: int, anim_key: str) -> str:
    """``"{METHOD}!{path}!{time}{keyword}{animation_key}"`` - the hashed string."""
    return f"{method}!{path}!{time_now}{KEYWORD}{anim_key}"


def encode_token(
    key_bytes: Sequence[int],
    time_now: int,
    digest16: bytes,
    rand: int,
    extra: int = ADDITIONAL_RANDOM_NUMBER,
) -> str:
    """Assemble the 70-byte token: ``[rand] + XOR(key|time|hash|marker, rand)``."""
    if not 0 <= time_now < 2 ** 32:
        raise ClockError(f"token clock value out of range: {time_now}")
    if not 0 <= rand <= 0xFF:
        raise ValueError(f"rand must be a single byte, got {rand!r}")

    payload = bytes(
        [
            *key_bytes,
            *[(time_now >> (8 * i)) & 0xFF for i in range(4)],
            *digest16,
            extra,
        ]
    )
    return base64.b64encode(bytes([rand]) + bytes(b ^ rand for b in payload)).decode().rstrip("=")