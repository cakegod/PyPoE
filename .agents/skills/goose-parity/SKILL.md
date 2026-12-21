---
name: goose-parity
description: Verify or review PyPoE Python-to-Goose behavioral parity, fixtures, and migration readiness.
---

1. Start with the Python tests listed in `docs/plans/goose.md`. Run them on the
   same resources and build as the candidate. A failing reference is not parity.
2. For `unique find`, build the candidate and run `tools/ci/goose-parity.sh` via
   Bash as documented. For new routes extend the cases with an explicit expected
   exit status. Never call a live service or use personal settings for comparisons.
3. Compare stdout and stderr separately, including order, encoding, final newline
   and empty results. Check aliases versus canonical names, malformed inputs and
   offline behavior. For writers use separate disposable HDD directories, compare
   relative filenames and bytes, and verify existing files survive failures.
4. Reproduce mismatches with the smallest synthetic fixture. Don't regenerate
   expected output from the port or normalize away differences. Document any
   approved contract change separately. Never commit game caches or account data.
5. Report commands, cases, first mismatch and untested platforms. Require debug
   and native checks plus the relevant Python suite before checking off a slice.
