# goose-test: implementation and verification plan

Target Goose v2026.6 first. Keep a reusable standalone project and import a squashed
Git subtree at `tools/vendor/goose-test` in PyPoE-C. A plain clone must work without
sibling checkouts, Python, submodules or a globally installed Goose. Pin and verify
the compiler; respect GOOSE_BIN. Keep all generated code, binaries, caches and
benchmark artifacts in `.cache/goose`. The README describes what ships today;
this document includes implementation status and remaining future work; the
README states what ships today. The migration feedback log
`docs/plans/goose-test-feedback.md` in the PyPoE checkout and `tests/feedback.sh`
name the completed fixes.

## Design constraints

Aim for the success path of handwritten code. Use direct calls, static generic
specialization and scoped data stacks, not reflection, boxed test objects, mutable
global fixture registries or per-assertion logging. No runtime source parsing.
Separate compact immutable metadata from outcomes. Use stable references inside
one ownership scope, never across worker boundaries. Build variable-size failures
at the destination, format only on failure, and keep passing records small. Use
flat typed messages, including inline variable-size variants where beneficial.
Do not treat language benchmark claims as framework measurements.

## Delivery order

1. **Discovery and assertions.** A Goose tool discovers explicitly named functions,
   rejects unsupported declarations, emits ordinary calls in stable order into a
   generated harness, then lets the compiler check signatures. Partition by suite
   to avoid giant C units. Support equality, truth, containment, absence and explicit
   failures. Non-local returns through a statically visible execution boundary
   restore stacks and run `defer`; test nested failures and teardown. No formatting
   on pass. Validate comments, strings, duplicate names, empty selections and
   nonzero exit on failure. Keep handwritten `main` programs usable during migration.
2. **Runner UX.** Namespaced test IDs, named subcases and indexed parameter ranges,
   list, filter and exact selection. Do not initialize unrelated fixtures. Print
   expected/actual, source file, line, expression where available, reproduction
   command, grouped totals and skips. Explicit skip reasons, last-failure reruns,
   stable ordering and cached builds. Record parameter cases separately from
   property iterations. Provide `run`, `list`, `verify`, and eventually `--failed`.
3. **Fixtures and processes.** Construct fixtures in lexical scopes, pass expensive
   immutable inputs by reference within a suite or worker, scope mutable data per
   case. Supervisor owns scratch directories and removes them even after failure.
   Use argv, stdin, captured separate stdout/stderr, per-child cwd/environment,
   offline defaults, limits, timeout and process-group termination. Test empty and
   quoted arguments, Unicode, binary output, simultaneous large streams, exits,
   signals and leaked children. Keep OS calls behind a minimal adapter (POSIX,
   then Windows); no shell interpretation of test arguments. No Python. Provide
   file/tree assertions and readable diffs. Migrate a real PyPoE-C suite early;
   then migrate validation, workflows and local_client, eliminating `emit` branches.
   Game fixtures and codecs stay in PyPoE-C. Test goose-lint as a second consumer.
4. **Backends.** Separate sequential TinyCC `run --debug` and optimized native
   `build` paths at generation time. Use persistent contained Goose workers for
   independent unit workloads. Schedule contiguous ranges of tiny cases, separate
   heavy jobs, preserve suite affinity, bound jobs by CPU and memory. Transfer
   IDs/seeds not fixtures. Track active work, collect abort messages with the first
   wait, replace failed workers and resume unfinished cases exactly once. Supervisor
   owns output ordering. Validate jobs=1 vs N, uneven batches, simultaneous aborts,
   bounded queues and deterministic reporting. Abort does not run defers. Stack
   overflow, exit, FFI crashes, leaked handles and hangs require process isolation,
   not contained threads. Debug in-process aborts also need process isolation.
5. **Properties.** Deterministic independent case seeds, `--seed` and `--case`,
   boundary strategies and indexed generation without building whole matrices
   are implemented. Shrinking covers monotone integers, non-monotone bounded
   integers (exhaustive within a budget, otherwise halving), two-variable bounded
   integers, and string/byte deletion; failures include seed/case and minimal
   values. **Future:** arbitrary user shrinker callbacks, structured/type-specific
   generators beyond bytes/strings/integers, and long-run RSS measurements.
   Existing tests verify identical seeds across repeated runs and `--failed`
   replay.
6. **Snapshots.** Text and byte comparisons with first difference and explicit
   review/approval; no automatic overwrite are implemented for file snapshots
   (`--approve`, diff review, approval history). **Future:** directory snapshots
   must catch missing, changed and unexpected paths; deduplicated verified binary
   packs still need evaluation against Base64 for load time, size and peak RSS,
   with rejection of malformed/truncated packs. Keep plain-text goldens diffable.
   Never derive expectations from the code tested.
7. **Benchmarks.** Optimized serial native samples only. Separate setup, warmup and
   measurement; consume outputs and inspect generated C to avoid dead-code removal.
   Record compiler/flags, input size, median/min, variance, throughput and peak RSS
   in fresh processes. Compare handwritten loop, generic assertions and parameter
   cases at one million checks; measure cold/warm builds, scheduling overhead,
   success/failure paths and real PyPoE-C data. Verify identical outputs. Keep
   changes on measured wins, not speculative optimizations. **Implemented:**
   `make bench` microbenchmarks and `tools/benchmark.sh` cold/warm plus row-vs-
   function partition measurements (numbers in the project plan). **Future:**
   versioned baselines and explicit regression thresholds; do not time TinyCC as
   a production build.
8. **Integration and reporting.** Human and machine reports (JSON Lines, JUnit XML),
   editor-friendly locations, CI gates, optional benchmark comparisons, filters,
   failed-case reruns and coverage only where supported. Test escaping, zero tests,
   duplicate IDs and crash reporting. Rebuild and verify from a clean isolated clone.

## Adoption gates

Before retiring a legacy runner: retain every original assertion, compare actual
case IDs and counts, run debug and optimized tests including negative controls,
record timing and peak memory, and verify offline execution. Treat missing data
as explicit skips, unresolved parity as failures outside the green gate, never
as passing coverage. Keep the migration inventory accurate. Update the standalone
repository first, then sync via `git subtree pull --prefix=tools/vendor/goose-test
<repository> main --squash`. Do not publish without approval.

## Adversarial review and measurement notes

The regression gate now exercises fresh per-backend completion records, zero
exit and deadline failures, invalid byte sequences, mixed skips and failures,
row replay, nested assertion lines, repeated contained aborts, generated-name
collisions, duplicate names, strict counts, linked fixture paths, trailing
child writes and transitive embedded input changes. See `tests/hostile.sh`,
`tests/check.sh` and `tests/cache.sh`. Install jq and xmllint for independent
report parsing. A failed gate must block subtree promotion.

On the PyPoE-C CLI suite, seven alternating optimized runs per variant with
two workers produced identical summaries. Returning resized capture buffers
instead of copying populated prefixes measured 0.8323 s versus 0.8168 s median,
both 15,636 KiB peak RSS. Do not retain that change. These measurements exclude
compilation, describe one machine and are not an assertion of significance.

Remaining experiments: measure reusable bounded buffers and streaming output
against this baseline before changing the FFI. Consider dynamic work stealing
only if timed stripes underutilize workers. Row-level sharding is not implemented:
rows in one test share state and run serially; split independent tables into
`test_*` functions and use native `--jobs` (measured in `tools/benchmark.sh`).
Track the cost of retaining row records and duplicate checks for large named
tables. Prefer explicit output manifests to guessing which files or snapshots
were intended. Evaluate whole executable reuse only with a complete link-input
manifest; don't skip the frontend on a guess about dependencies. Test process
isolation separately from contained worker recovery, particularly detached
processes and abrupt exits. Non-POSIX process adapters remain future work.
