# PlazaPanel Phase 54 — PHP Version UI Button and Safer Bulk Apply

Phase 54 adds the safer control layer for PHP version switching:

- `--skip-missing` support for bulk apply;
- PHP action helper for view/UI use;
- optional `apply_php_version_view` route if patching succeeds;
- audit command for PHP UI/action wiring;
- readiness scripts.

This phase keeps the implementation safe and reversible.
