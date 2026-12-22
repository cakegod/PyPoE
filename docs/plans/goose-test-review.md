# Goose-test adversarial review — 2026-12-22

Reviewed standalone `goose-test` at `f703071`, vendored in PyPoE-C at `4c2ab44d`, Goose v2026.6. **Findings, not completed fixes.** Pause bulk migration into named cases until the false successes and quadratic lookup are resolved.

## P0: reproducible incorrect results

1. `testing/testing.goose` (`execute`, `run_row`, `generated`): `t.expect_cases(3); t.cases(3) { i => t.truth(true); if i == 1 { return; } if i == 2 { t.fail("third"); } };` exits the named function, not the block. Debug and native returned 0 even with `--strict`: one pass, two iterations. `iteration` stays active and suppresses final checks. Separate nested execution from outer finalization, reject incomplete callbacks, count completed cases, preserve legitimate fail/skip/context returns. Test named, indexed, generated and nested contexts. Consider explicit skip-case API and lint for bare callback returns.
2. `runner/common.inc` + `goose-test` history merge: `t.generated(3) { i => t.truth(i != 1); };` fails, then `--case 0` passes and `--failed` finds nothing. Track property failures by test, seed and index. Clear only verified counterexamples; retain unrelated failures across partial runs. Merely suppressing parent `done` on partial success prevents loss but cannot clear a repaired counterexample. Test multiple seeds, replay, full pass and partial repair.
3. `testing/testing.goose` (`same_json`): `json_equal("9223372036854775808", "9223372036854775809")` passed on both backends. `json::Value.Num` rounds via f64. Preserve number tokens before rounding, validate original JSON, distinguish strings and numbers, define `1` vs `1.0` vs `1e0` semantics. Test reordered objects, escaped strings, large unsigned integers, adjacent decimals, invalid input and duplicate keys. Approximation must be explicit.
4. `process/spawn.c` + `process/process.goose`: `expect(["/bin/sh", "-c", "kill -TERM $$"], Command {}, 143)` passed. Shell status 128+signal is not a normal exit. Distinguish exited/signaled/timeout/output limit/spawn error internally; preserve compatibility only at low-level command boundary. Pair with a real `exit 143` positive test.

## Performance baseline and follow-up

Native microbenchmark: identical cheap assertion/checksum per iteration. Generated cases omit independent reports. Full runner medians: three quiet runs, build excluded.

| Cases | Named ms | Indexed ms | Generated ms | Full named ms |
|---:|---:|---:|---:|---:|
| 2000 | 11.45 | 0.126 | 0.0007 | 117 |
| 4000 | 45.05 | 0.320 | 0.0013 | 158 |
| 8000 | 187.37 | 0.569 | 0.0026 | 325 |

- P1: `run_row` scans all preceding labels per insertion. Use a collision-checked dictionary over stable stored labels; verify near-linear scaling. Parse retry history once instead of formatting and searching the full text per row.
- P1: Keep numeric identities numeric until reporting. Use compact variant outcomes; omit per-row clocks unless timings or structured reports need them. Quiet output still needs correct counts, history cleanup and failures. Generated C confirmed explicit row/result copies in addition to queue transfer. Minimize successful payloads and construct results in place.
- P1/P2: `runner/parallel.inc` joins before draining an unbounded queue; repeated aborts rebuild remaining stripes. Drain incrementally, bound batches, preserve deterministic ordering, fail-fast and exactly-once crash accounting. Never block producers on a bounded queue while joining before draining.
- Benchmark named/indexed/generated scaling, failed lookups, worker success and crash loads, large JSON/binary failures, tiny process output vs capture buffers, cold/warm builds and real PyPoE-C suites. Compare native time, peak RSS and identical reports/history before keeping optimizations. Binary catalogs only if measured worthwhile.

## Interrupted work and restart

Uncommitted draft **only in sibling `../goose-test`**, not in this subtree or available to cloud clones. Inspect `git status` there, including new `tests/guards.goose` and appended `tests/hostile.sh`. Draft touches testing, process and common runner. It does **not compile**. Last debug attempt:

- `testing/testing.goose:104`: cannot index variable-size `Row[>..]` with `t.rows[t.rows.len-1]`. Check pinned docs for push reference binding or use separate stable owned label storage. Verify lifetime and duplicate handling.
- `:226`: JSON nodes contain relative references; use `for &node in nodes` instead of copying.
- `:43`: compiler also reported `return from execute: no enclosing call` via generated property. Recheck after first two errors. Check generated dispatch and keep assertion calls inside an `execute` boundary.

From PyPoE-C: `export GOOSE_BIN=$(tools/goose compiler-path); cd ../goose-test`. Run `./goose-test run tests/guards.goose --debug --strict` and `--native --strict`: require four specific behavioral failures, not compiler errors. Verify partial replay and positive controls, then `make test` and expanded `make bench`. Commit tested fixes there before `git subtree pull --prefix=tools/vendor/goose-test ../goose-test main --squash` from PyPoE-C. Recheck vendored integration. Do not mark draft changes as verified.

## Cloud checkout

The complete uncompiled sibling draft is saved as `docs/plans/goose-test-draft.patch`. From the repository root run `git apply --directory=tools/vendor/goose-test docs/plans/goose-test-draft.patch` once, then `export GOOSE_BIN=$(tools/goose compiler-path); cd tools/vendor/goose-test` to resume without the sibling checkout. Install the pinned compiler first with `tools/goose install` if needed.
