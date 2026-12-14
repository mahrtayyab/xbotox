# xbotox

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![PyPI version](https://img.shields.io/pypi/v/xbotox.svg)](https://pypi.org/project/xbotox/)
[![PyPI Downloads](https://static.pepy.tech/personalized-badge/xbotox?period=total&units=INTERNATIONAL_SYSTEM&left_color=BLACK&right_color=GREEN&left_text=PyPI%20Downloads)](https://pepy.tech/projects/xbotox)

`xbotox` generates the `x-client-transaction-id` header used by the X web client.

> Unlike other implementations that hardcode the build-specific byte indices, xbotox recovers them dynamically from X's JavaScript at runtime , so it keeps working when X rolls its frontend. It works seamlessly with both logged-in and logged-out sessions.

## Installation

Requires Python 3.11 or newer. Install from PyPI:

```sh
python -m pip install xbotox
```

To install from a source checkout instead:

```sh
python -m pip install .
```

## Usage

### Dynamic (recommended)

Fetches the page and the signer chunk, recovering the indices for the current build:

```python
from xbotox import XBotox

async def transaction_id(url: str, method: str = "GET") -> str:
    client = await XBotox.from_url()          # recovers indices dynamically
    return await client.generate_token(url, method)
```

`from_url(..., fallback=False)` raises instead of falling back to defaults when
extraction fails useful in CI to catch a client rollover loudly.

### Offline / HTML-only

If you already have the page HTML, use `from_html` (uses the default indices, or
ones you supply):

```python
from xbotox import XBotox, Indices

client = XBotox.from_html(page_html)
# or pin known-good indices (x-web bundle, verified Dec 2026):
client = XBotox.from_html(
    page_html,
    indices=Indices(row=24, frame_time=(8, 3, 14))
)
tid = await client.generate_token(url, method)
```

> **Note:** `generate_token` only signs hosts the web client signs
> (`jf|grok|api|mobile.(twitter|x).com`). To sign any `(method, path)`
> explicitly, call the private `_generate(method, path)`.

## How it works

### What is `x-client-transaction-id`?

X's web client attaches this header to its private API calls (GraphQL,
`api.x.com`, `jf.x.com`, …). Without a valid value the server refuses to route
the request typically returning a `404` (not a `401`/`403`). The value is a
signed, time-stamped token derived from three inputs baked into the page and
X's JavaScript.

### The token layout

A token is **70 bytes**, base64-encoded (standard alphabet, `=` stripped) →
**94 characters**:

| Offset | Size | Field |
|-------:|-----:|-------|
| `0`      | 1  | random **mask** byte |
| `1–48`   | 48 | **site-verification key** (base64-decoded from the page meta tag) |
| `49–52`  | 4  | **`timeNow`**, little-endian |
| `53–68`  | 16 | first 16 bytes of **`sha256(preimage)`** |
| `69`     | 1  | constant marker **`0x03`** |

Every byte after the mask is XORed with the mask byte:

```
token = base64( mask || XOR(key || timeLE || sha256(preimage)[:16] || 0x03, mask) )
```

The hash preimage is:

```
preimage = f"{METHOD}!{path}!{timeNow}obfiowerehiring{animationKey}"
timeNow  = floor((now_ms − 1682924400·1000) / 1000)      # epoch 2023-05-01T07:00:00Z
```

- `METHOD` / `path` are those of the **request being signed** (path only, no query).
- `obfiowerehiring` is a fixed salt ("obf io we're hiring").
- `animationKey` is a hex string derived from the page (see below).

Because the leading mask byte is random, **two tokens for the same request
differ** — compare them only after unmasking.

### The three inputs

| Input | Source | Notes |
|-------|--------|-------|
| **Key** | `<meta name="twitter-site-verification" content="…">` | base64 → 48 bytes |
| **Frames** | the four `<svg id="loading-x-anim-N">` elements | the 2nd `<path>` of each carries the animation data |
| **Indices** | X's JS signer chunk | recovered **dynamically** (see below) |

### The animation key

The animation key is a deterministic function of the key bytes and the frames:

```
frame      = key_bytes[5] % 4                 # which of the 4 SVGs
row        = key_bytes[row_index] % 16        # which cubic segment
frame_time = js_round( Π(key_bytes[i] % 16 for i in frame_time_indices) / 10 ) * 10
t          = frame_time / 4096                # bezier progress in [0, 1]
```

The chosen SVG path's `d` attribute is parsed (`d[9:].split("C")`, all digit
runs kept) into rows of 11 numbers, interpreted as a CSS-like keyframe:

| Field | From | Mapping |
|-------|------|---------|
| `fromColor` | `row[0..2] + 1.0` | 0–255 |
| `toColor`   | `row[3..5] + 1.0` | 0–255 |
| `toRotation`| `row[6]` | `solve(60, 360, floor)` |
| bezier ctrl | `row[7..]` | `solve(isOdd(i) ? −1 : 0, 1, round2)` |

A cubic-bezier solver (bisection, `1e-5` tolerance) samples the easing at `t`;
colour and rotation are interpolated, the rotation becomes a 2D matrix, and the
result is hex-encoded (with the client's exact rounding / casing quirks) and
stripped of `.`/`-`, with `"00"` appended.

### Dynamic index discovery

The indices (`row_index`, `frame_time_indices`) live in X's **signer JS**, not
the HTML, and change between builds. `xbotox` resolves them at runtime:

```
x.com HTML
  └─ entry-client-<hash>.js                     (absolute URL in the page)
       └─ getClientTransactionId:(e,t)=>FN(e,t,flag)
            └─ resolve FN's import → wrapper chunk   (e.g. C5gQmDtZ.js)
                 └─ __vite__mapDeps[…] → signer chunk (e.g. CN60iSQK.js)
                      └─ detect by epoch "16829244", regex the indices
```

The signer is a **lazy** dependency — it lives in the wrapper's
`__vite__mapDeps` manifest, not as a literal `import`. So `xbotox` expands that
manifest first (in array order) and identifies the signer by the epoch constant
`1682924400` (minified `16829244e2`). It then extracts the indices with:

```python
# Matches both builds: x-web "(t[24],16)" and responsive-web "(n[24], 16)".
INDICES_REGEX = re.compile(r"\(\w{1,2}\[(\d{1,2})\],\s*16\)")
# first match = row_index, the rest = frame_time_indices
```

If extraction fails, it falls back to `DEFAULT_INDICES` (with a warning) so you
keep running, but you can set `fallback=False` to fail loudly instead.

### Decoding tokens

`xbotox.debug` unwraps a token back into its components, so you can inspect
what was signed and verify it against a known `(method, path, animation_key)`:

```python
from xbotox.debug import decode_token, format_token, verify_signature

# Pretty-print the token's fields:
print(format_token(tid))
# length        : 70 bytes
# mask          : 0x21
# key (b64)     : G43ypv08…
# time_now      : 113469289
# generated at  : 2026-12-04T14:14:49+00:00
# sha256 prefix : 9a2f…
# marker        : 3

# Or access the fields programmatically:
d = decode_token(tid)
d.key_b64, d.time_now, d.generated_at, d.sha256_prefix, d.marker
```

**Recoverable:** mask, key bytes, `time_now` (→ exact timestamp), hash prefix,
marker.
**Not recoverable:** the signed `method`/`path`/`animationKey` — SHA-256 is
one-way. You can only **verify a guess**:

```python
verify_signature(tid, "POST", "/1.1/flow/viewer.json", client.animation_key)  # True/False
```

This is also how the test suite proves byte-equivalence with X's own signer:
capture a real browser token, read `time_now` from it, recompute, and compare
`payload_of(browser_tid) == payload_of(your_tid)`.

### Maintenance & build rollovers

X changes its frontend regularly. The pieces that can break, in order of
likelihood:

| Symptom | Cause | Fix |
|---------|-------|-----|
| `IndicesError` | signer minification changed | update `INDICES_REGEX` |
| `SignerNotFoundError` | entry/wiring markup changed | update discovery regexes |
| valid token but `404` | indices/math changed | re-record fixture, diff stages |
| `PageKeyError` | meta/frames markup changed | update `models.py` parsers |

Because indices are recovered dynamically, most rollovers are handled
automatically. A fixture test comparing your output against a real
browser-generated token (after unmasking) turns any remaining breakage into a
loud CI failure instead of silently-emitted rejected tokens.

### Legal & ethical use

This project reproduces an **anti-automation obfuscation** layer for
interoperability and research. It does **not** bypass authentication, it signs
requests made with the account owner's own cookies. Respect X's Terms of
Service and rate limits; use it for personal, lawful access.

## Credits

The algorithm was reverse-engineered by the community and has been ported
through several implementations:

- [**iSarabjitDhiman/XClientTransaction**](https://github.com/iSarabjitDhiman/XClientTransaction) - Python
- **Teskann/QuaX** - Dart
- [**nite/x-mcp**](https://git.nite07.com/nite/x-mcp) - TypeScript, byte-verified against X's own signer

The **dynamic index discovery** (resolving the signer through the entry script's
`getClientTransactionId` wiring and its `__vite__mapDeps` manifest) and the
`xbotox` API are original to this project.

## License

MIT — see [LICENSE](LICENSE).