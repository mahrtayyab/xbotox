from __future__ import annotations
import re

META_RE = re.compile(r'<meta[^>]+name="twitter-site-verification"[^>]+content="([^"]+)"')
META_RE_ALT = re.compile(r'content="([^"]+)"[^>]+name="twitter-site-verification"')

_FRAME_ID_RE = re.compile(r"loading-x-anim-(\d+)")

#: Unix epoch (seconds) that the token clock is relative to: 2023-05-01T07:00:00Z.
EPOCH_SECONDS = 1682924400
EPOCH_OFFSET_MS = EPOCH_SECONDS * 1000

#: Hard-coded salt mixed into the SHA-256 preimage by the browser client.
KEYWORD = "obfiowerehiring"

#: Constant trailing byte of the XOR'd payload (``0x03`` on the wire).
ADDITIONAL_RANDOM_NUMBER = 3

#: Total animation timeline; ``frame_time / TOTAL_TIME`` is the bezier progress.
TOTAL_TIME = 4096

#: Size of the decoded site-verification key.
KEY_SIZE = 48

#: Size of the decoded token: 1 (pad) + 48 (key) + 4 (time) + 16 (hash) + 1 (marker).
TOKEN_BYTES = 70

#: Length of a base64 (unpadded) encoded token.
TOKEN_LENGTH = 94

# NOTE: the build-specific KEY_BYTE indices (row / frame / frame_time) now live
# in ``indices.py`` as ``DEFAULT_INDICES`` and are recovered dynamically there.

#: Hosts that receive the header, as seen in the client's ``ic`` regexp.
ALLOWED_HOSTS_PATTERN = r"^(?:(?:jf|grok|api|mobile)\.)?(?:twitter|x)\.com$"

#: Hosts explicitly excluded even though they would otherwise match (client's ``ac``).
EXCLUDED_HOSTS_PATTERN = r"^caps\.(?:twitter|x)\.com$"

#: ``jf.*`` traffic is signed with this constant (path, method) pair.
JF_HOST_SUFFIX = ".jf.x.com"
JF_HOST = "jf.x.com"
JF_PATH = "jf"
JF_METHOD = "PATCH"
# NOTE: the authoritative INDEX regex / signer markers live in ``indices.py``.
# They are mirrored here only for backwards compatibility. Both builds seen in
# the wild are matched by the same expression:
#   x-web          (t[24],16)  (t[8],16) (t[3],16) (t[14],16)
#   responsive-web (n[24], 16) (n[25], 16) (n[37], 16) (n[43], 16)
# ``\w{1,2}`` is required: the responsive-web build uses two-character minified
# identifiers, so the old ``\w{1}`` silently failed on it.
INDICES_REGEX = re.compile(r"\(\w{1,2}\[(\d{1,2})\],\s*16\)")
# ``0x644f6370`` is the obfuscated form of the epoch and appears in both builds;
# the decimal/``e2` forms cover builds where the constant was inlined.
_SIGNER_MARKERS = ("16829244", "obfiowerehiring", "0x644f6370", "16829244e2")

_ENTRY_URL_RE = re.compile(r"https://abs\.twimg\.com/x-web/x-web/entry-client-[\w-]+\.js")
_TID_WIRING_RE = re.compile(r"getClientTransactionId:\(\w+,\w+\)=>(\w+)\(")
_ONDEMAND_RE = re.compile(r",(\d+):[\"']ondemand\.s[\"']")
_ONDEMAND_HASH = r',{}:"([0-9a-f]+)"'
_IMPORT_RE = re.compile(r"""(?:from|import)\s*\(?\s*["'`]([^"'`]+\.js)["'`]""")
_MAPDEPS_RE = re.compile(r"m\.f\|\|\(m\.f=(\[.*?\])\)\)", re.S)
_BUILD_ROOT = "https://abs.twimg.com/x-web/x-web/"
_ALLOWED_RE = re.compile(ALLOWED_HOSTS_PATTERN, re.IGNORECASE)
_EXCLUDED_RE = re.compile(EXCLUDED_HOSTS_PATTERN, re.IGNORECASE)
_NUMBERS = re.compile(r"[^\d]+")
