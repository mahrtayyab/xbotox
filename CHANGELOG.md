# Changelog

All notable changes to this project will be documented in this file.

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