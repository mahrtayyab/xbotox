from __future__ import annotations
import re

META_RE = re.compile(r'<meta[^>]+name="twitter-site-verification"[^>]+content="([^"]+)"')
META_RE_ALT = re.compile(r'content="([^"]+)"[^>]+name="twitter-site-verification"')

#: ``id="loading-x-anim-N"`` ... up to the end of the enclosing SVG element.
_SVG_FRAME_RE = re.compile(r'id="loading-x-anim-(\d)"[^>]*>(.*?)</svg>', re.S)
_PATH_D_RE = re.compile(r'<path[^>]*\sd="([^"]+)"')
_ANY_D_RE = re.compile(r'\sd="([^"]+)"')
_ID_RE = re.compile(r'id="loading-x-anim-(\d)"')


#: Unix epoch (seconds) that the token clock is relative to: 2023-05-01T00:00:00Z.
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

# Recovered by instrumenting ``Math.round`` / ``getAttribute`` in the live page and
# solving the resulting system over six independent page loads. These are properties
# of the *build*, not of the protocol: re-derive them if the client is rolled over.
#
#   key_bytes[ROW_INDEX] % 16                -> which row of the chosen SVG frame
#   key_bytes[FRAME_INDEX] % 4               -> which of the four loading-x-anim SVGs
#   product(key_bytes[i] % 16 for i in ...)  -> raw frame time, rounded to 10
ROW_INDEX = 39
FRAME_INDEX = 5
FRAME_TIME_INDICES = (3, 17, 35)

#: Hosts that receive the header, as seen in the client's ``ic`` regexp.
ALLOWED_HOSTS_PATTERN = r"^(?:jf|grok|api|mobile)\.(?:twitter|x)\.com$"

#: Hosts explicitly excluded even though they would otherwise match (client's ``ac``).
EXCLUDED_HOSTS_PATTERN = r"^caps\.(?:twitter|x)\.com$"

#: ``jf.*`` traffic is signed with this constant (path, method) pair, whatever the
#: actual request looked like. This is why ``jf.x.com/onboarding/web/landing`` is
#: signed as ``PATCH jf``.
JF_HOST_SUFFIX = ".jf.x.com"
JF_HOST = "jf.x.com"
JF_PATH = "jf"
JF_METHOD = "PATCH"

_ALLOWED_RE = re.compile(ALLOWED_HOSTS_PATTERN, re.IGNORECASE)
_EXCLUDED_RE = re.compile(EXCLUDED_HOSTS_PATTERN, re.IGNORECASE)
_NUMBERS = re.compile(r"[^\d]+")
