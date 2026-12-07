# 15: Restore the offline test suite and CI

**What to build:** Give contributors a reliable default test run from a clean checkout without installed games or a network connection.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] Replace the stale item test's removed private map and obsolete exporter entry point with explicit cases that assert meaningful output.
- [ ] Retain useful binary, schema, and translation coverage. Separate tests that require installed game data, the patch service, or a live wiki from the offline suite.
- [ ] CI runs the offline tests and reports failures. This ticket is not a gate for the existing-build export or the editor release.
