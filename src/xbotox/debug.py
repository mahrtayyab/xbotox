"""Decode and verify x-client-transaction-id tokens."""
from __future__ import annotations

import base64
import datetime
import hashlib
from dataclasses import dataclass

from .constants import EPOCH_SECONDS, KEYWORD, TOKEN_BYTES


@dataclass
class DecodedToken:
    raw_length: int  # 70 for a valid token
    mask: int  # the leading random XOR byte
    key_b64: str  # the 48-byte site-verification key, as base64
    key_bytes: bytes
    time_now: int  # seconds since the token epoch
    generated_at: datetime.datetime
    sha256_prefix: bytes  # first 16 bytes of the digest
    marker: int  # constant trailing byte (3)


def decode_token(tid: str) -> DecodedToken:
    """Unmask and parse a 94-character x-client-transaction-id."""
    raw = base64.b64decode(tid + "=" * (-len(tid) % 4), validate=True)
    if len(raw) != TOKEN_BYTES:
        raise ValueError(f"token is {len(raw)} bytes, expected {TOKEN_BYTES}")

    mask = raw[0]
    payload = bytes(b ^ mask for b in raw[1:])  # undo the XOR mask

    key_bytes = payload[:48]
    time_now = int.from_bytes(payload[48:52], "little")

    return DecodedToken(
        raw_length=len(raw),
        mask=mask,
        key_b64=base64.b64encode(key_bytes).decode().rstrip("="),
        key_bytes=key_bytes,
        time_now=time_now,
        generated_at=datetime.datetime.fromtimestamp(
            EPOCH_SECONDS + time_now, datetime.timezone.utc
        ),
        sha256_prefix=payload[52:68],
        marker=payload[68],
    )


def verify_signature(tid: str, method: str, path: str, animation_key: str,
                     keyword: str = KEYWORD) -> bool:
    """True iff (method, path, animation_key) at the token's own clock reproduce
    the embedded hash prefix. This is the only way to 'read' the signed parts,
    since SHA-256 is one-way."""
    d = decode_token(tid)
    preimage = f"{method}!{path}!{d.time_now}{keyword}{animation_key}"
    return hashlib.sha256(preimage.encode()).digest()[:16] == d.sha256_prefix


def format_token(tid: str) -> str:
    """Return a human-readable breakdown of the token's components."""
    d = decode_token(tid)
    return (
        f"length        : {d.raw_length} bytes\n"
        f"mask          : 0x{d.mask:02x}\n"
        f"key (b64)     : {d.key_b64}\n"
        f"time_now      : {d.time_now}\n"
        f"generated at  : {d.generated_at.isoformat()}\n"
        f"sha256 prefix : {d.sha256_prefix.hex()}\n"
        f"marker        : {d.marker}"
    )
