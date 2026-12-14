# Changelog

All notable changes to this project will be documented in this file.

## [0.2.4] - 2026-12-14

### Fixed
- **Signer discovery now works against the live frontend.** Two independent
  defects kept dynamic extraction from ever succeeding. The wrapper lazy-loads
  the signer via a dynamic `import(`./x.js`)`; that target was dynamic-import
  entry #0 but ``__vite__mapDeps`` entry #1517 of 1525, so the chunk budget was
  exhausted before the signer was requested. Dynamic imports are now probed
  first.
- `_is_signer` matched on any marker substring, so it accepted decoy chunks
  (the wrapper carries `loading-x-anim-svgs` and `x-client-transaction-id`
  without deriving the key) and stopped the paging loop early. Detection is now
  structural: the KEY_BYTE index expressions plus either an inlined epoch or two
  independent weak signals.
- `follow` was swallowed by `**kwargs`, so `follow=False` silently did nothing.
  It is now an explicit parameter.
- `batch_size=0` left the paging cursor unadvanced and hung the caller. Invalid
  `max_chunks`/`batch_size` now raise `ValueError`.
- The chunk budget now counts every attempted request (including 404s) and clips
  the final batch to the remaining budget.
- Transport and programming errors propagate instead of being masked as
  "No Signer JS found"; a parsed-but-unusable signer keeps its `IndicesError`.
- `INDICES_REGEX` widened from `\w{1}` to `\w{1,2}`, so responsive-web's
  two-character minified identifiers match.
- `_IMPORT_RE` now matches bare `import "./x.js"` (no parentheses).
- Frame parsing rewritten with `HTMLParser` so a frame ID on an SVG or on a
  wrapper with nested children both resolve; nested or out-of-range frames raise
  `PageKeyError`.
- Site key and decoded token lengths are validated (`KEY_SIZE`, `TOKEN_BYTES`).

### Changed
- `DEFAULT_INDICES` corrected to `row=24`, `frame_time=(8, 3, 14)`.
- `_SIGNER_MARKERS` extended with `0x644f6370` and `16829244e2`.
- `XBotox.from_url` exposes `max_chunks` and `batch_size`.
- `_generate` uses the cached `animation_key` instead of recomputing per call.
- Fallback warning now includes the underlying error.
- Host allowlist accepts bare `x.com` and `twitter.com`.
- `pyproject.toml` version bumped to `0.2.4`.

### Added
- `test_indices.py`, `test_discovery.py`, `test_validation.py`, plus extra
  `test_transaction.py` coverage (30 passed, 1 skipped).
- `.github/workflows/publish.yml`: publishes to PyPI via OIDC trusted publishing
  only on a version bump newer than both the pushed-from commit and PyPI,
  testing the built wheel first.
- Live rollover check gated to scheduled/manual CI runs; pushes and PRs stay
  offline.

## [0.2.1] - 2026-12-06
- Updated default Indices
- Removed redundant debug code

## [0.2.0] - 2026-12-04

### Added
- **Dynamic index discovery**: The signer JS chunk is now resolved at runtime via the entry script's `getClientTransactionId` wiring and its `__vite__mapDeps` manifest. No more hardcoded indices.
- `xbotox.debug` module with `decode_token`, `format_token`, and `verify_signature` for inspecting and validating generated tokens.
- `Indices` dataclass and `DEFAULT_INDICES` fallback mechanism.
- `XBotox.from_url(fallback=False)` to fail loudly if dynamic extraction fails, ideal for CI.

### Changed
- Updated `DEFAULT_INDICES` to the current live build: `row=39`, `frame_time=(31, 19, 41)`.
- `pyproject.toml` version bumped to `0.2.0`.
- README completely rewritten to document the new architecture, token layout, and maintenance playbook.

### Fixed
- Corrected the `EPOCH_SECONDS` comment to accurately reflect `2023-05-01T07:00:00Z`.
- Fixed import-walking in dynamic discovery to include backtick dynamic imports (`import(\`...\`)`) and prioritize the lazy `mapDeps` manifest where the signer actually lives.

---

## [0.1.0] - 2026-12-04

### Added
- Initial release.
- Basic HTML-only token generation using hardcoded indices.
- `wreq`-based async fetching.