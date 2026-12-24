# Goose-test adversarial review — 2026-12-22

Historical review of standalone `goose-test` at `f703071`, vendored at
`4c2ab44d` with Goose v2026.6. The four correctness failures below were
addressed in `7281fa1abedb297c3ebc6e0a52747c9812c7782a`; subsequent exact-row
identity and replay fixes include `a85b4b57b5f05663ca31ad60a8d7223da3a740c0`.
The current `tools/vendor/goose-test/tests/guards.goose` and `hostile.sh`
exercise all four failures in debug and native, including partial retry
history, positive JSON controls and separate process status. Current API and
follow-up results are in [goose-test.md](goose-test.md) and
[the feedback log](goose-test-feedback.md). The historical baseline is not a
current performance result.

## P0: reproducible incorrect results

1. `testing/testing.goose` (`execute`, `run_row`, `generated`): `t.expect_cases(3); t.cases(3) { i => t.truth(true); if i == 1 { return; } if i == 2 { t.fail("third"); } };` exits the named function, not the block. Debug and native returned 0 even with `--strict`: one pass, two iterations. `iteration` stays active and suppresses final checks. Separate nested execution from outer finalization, reject incomplete callbacks, count completed cases, preserve legitimate fail/skip/context returns. Test named, indexed, generated and nested contexts. Consider explicit skip-case API and lint for bare callback returns.
2. `runner/common.inc` + `goose-test` history merge: `t.generated(3) { i => t.truth(i != 1); };` fails, then `--case 0` passes and `--failed` finds nothing. Track property failures by test, seed and index. Clear only verified counterexamples; retain unrelated failures across partial runs. Merely suppressing parent `done` on partial success prevents loss but cannot clear a repaired counterexample. Test multiple seeds, replay, full pass and partial repair.
3. `testing/testing.goose` (`same_json`): `json_equal("9223372036854775808", "9223372036854775809")` passed on both backends. `json::Value.Num` rounds via f64. Preserve number tokens before rounding, validate original JSON, distinguish strings and numbers, define `1` vs `1.0` vs `1e0` semantics. Test reordered objects, escaped strings, large unsigned integers, adjacent decimals, invalid input and duplicate keys. Approximation must be explicit.
4. `process/spawn.c` + `process/process.goose`: `expect(["/bin/sh", "-c", "kill -TERM $$"], Command {}, 143)` passed. Shell status 128+signal is not a normal exit. Distinguish exited/signaled/timeout/output limit/spawn error internally; preserve compatibility only at low-level command boundary. Pair with a real `exit 143` positive test.

## Historical performance baseline and recommendations

These findings describe the reviewed revision. Current label/retry indexes
and bounded runner fixes supersede the original quadratic lookup and
queue/replay recommendations; remeasure using the same workloads.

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

## Superseded recovery handoff

The original report is recoverable with `git show 670670ffd3b88bbcb860512771d6608a94207b81:docs/plans/goose-test-review.md`.
The uncompiled sibling-checkout draft was archived at `0f387a1266b4a14c2500d04d127678449bcd3bab:docs/plans/goose-test-draft.patch`.
It is superseded by the compiled, tested subtree fixes; do not apply it to the
current checkout. Preserve the test and benchmark workloads when evaluating
future changes; run the vendored suite rather than restarting that draft.
