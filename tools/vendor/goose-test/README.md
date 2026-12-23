# goose-test

A small Goose v2026.6 test runner. Linux x86-64, Bash, GCC and a recent glibc;
use GNU coreutils, findutils, flock and Linux 5.3+ with pidfd_open. No Python dependencies.

```sh
make setup
make test
./goose-test list examples/basic.goose
./goose-test check examples/basic.goose
./goose-test run examples/basic.goose --debug --filter bits --seed 76 --case 0
./goose-test verify examples/commands.goose --jobs 2
./goose-test run examples/basic.goose --json .cache/goose/events.jsonl --junit .cache/goose/results.xml
make bench
```

Call from the project root using one relative file path per invocation. In a subtree
set GOOSE_WRAPPER to the absolute path of the host project's compiler wrapper.
Use `GOOSE_BIN` for an installed compiler. `check` checks both generated programs;
`run` defaults to native, one worker; `verify` runs debug then native. `--failed`
retries recorded failures; partial runs retain unselected failures. Filter by substring of the listed ID.
Do not run two copies of the same suite concurrently if using failure history.

## Writing a suite

```goose
import testing from "../testing";
fn test_double(t: Test&) {
    t.cases(10) { i => t.equal(i+i, 2*i); };
}
```

Use a module filename that is a Goose identifier, except `std`, `os`, `json` and
`goose_test_runner`, which the generated harness reserves. Top-level `test_`
declarations become direct calls; no user `main`. Discovery lexes declarations
and the compiler validates signatures. Use plain relative package imports.
Generated code is cached under `.cache/goose`. See `examples` and `tests` for
passing and negative fixtures.

* `equal(actual, expected)`, `truth`, `contains`, `excludes`, `fail`, `skip`
  and read-only `snapshot(actual, path)` return through a statically checked
  boundary. Framework assertion failure runs deferred cleanup. Test helpers
  that propagate assertions should be generic in `t`.
* Bare `return` inside a `named`, `cases`, `context` or `generated` callback
  is rejected as an incomplete case; it cannot silently end the test. Legitimate
  `t.fail`, `t.skip` and context returns propagate with their reasons intact.
* `generated(n)` and seeded `property(n)` stop at the first failure. History
  labels include seed and index (`test[seed=S,case=I]`); `--failed` replays
  recorded seed/case failures. A partial `--case` or single-seed pass leaves
  unrelated history; a full pass clears only counterexamples verified for its
  seed, and a passing replay clears the exact verified entry.
  `integer_property(n, upper)` shrinks nonnegative integers by binary search
  for **monotone** predicates only.
* `import process from "../process";` adds `t.temp_dir()` and
  `t.command(argv, input, cwd, timeout_ms, per_stream_limit, environment)`.
  Defaults: empty input, inherited cwd, 10000 ms, 65536 bytes, inherited env.
  Nonempty environment **replaces** the process environment. Use absolute
  executables for predictable resolution. Returns status, stdout, stderr;
  timeout -2, overflow -3. `t.command` keeps the legacy `128+signal` encoding;
  `t.capture`, `t.run` and `t.expect` distinguish signals as `-128-signal`.
  `t.expect` rejects a signaled process even when `expected` is `143`, while a
  real `exit 143` matches. No shell is added. Scratch directories are scoped to
  a test ID; launchers remove them on exit.
* Native workers run independent stripes of tests. Expected assertion failures
  return normally. On contained abort the supervisor reports that ID and
  reschedules only unfinished cases. Debug runs serially; an actual abort there
  stops execution. A suite exit without a matching completion record fails,
  even with status zero. The watchdog stops hangs but cannot resume a killed suite. Use `command` for those cases. Keep test stdout quiet when
  order matters. `verify` runs both backends even when one fails, then returns
  failure; it writes the native report last.
* `make bench` runs the assertion microbenchmark and `benchmarks/runner.sh`:
  named/indexed/generated scaling, failed-row replay, worker success/crash
  loads, cold/warm builds, a real project suite (`goose/tests/description.goose`
  verified in debug and native mode when present), large JSON/binary failures
  and tiny process capture with default versus small buffers. It prints elapsed
  time and peak RSS, and stops when a benchmark exits with an unexpected status.
  Use `BENCH_RUNS=1` for a quick pass. Compare locally; timings are not portable
  promises.

The [implementation plan](docs/plan.md) includes future work, including user-defined
shrink strategies, benchmark APIs, snapshot approval and packs.

## Isolated CLI tests

`temp_dir()` reuses one test directory; `sandbox()` makes a fresh directory
per call. `verify` never reuses a directory between debug and native executions.
Use `write_fixture` for trusted synthetic data in that directory. It creates
parent directories without following symlinks beneath the supplied root. It
replaces existing files rather than truncating linked targets. The directory
is a convenience for trusted tests, not an OS security boundary.

```goose
import testing from "../testing";
import process from "../process";
fn test_file(t: Test&) {
    let tmp = t.sandbox();
    t.write_fixture(tmp, "data/greeting", "hello");
    let out, err = t.expect(["/bin/cat", "data/greeting"], ProcessOptions { cwd: tmp, limit: 32 });
    t.equal(out, "hello");
    t.equal(err.len, 0);
}
```

`t.expect(argv, options, expected_exit)` checks the exit code (default 0) and
returns both streams. Use `t.run(argv, options)` to check status yourself;
normal exits are nonnegative and signals are `-128-signal`. Test history keys
omit source lines, so editing comments won't change a rerun. A selected
`--case` jumps directly to one index; nested ranges are rejected.

## Independent rows and diagnostics

```goose
fn test_formats(t: Test&) {
    t.expect_cases(2);
    for fmt in ["csv", "json"] {
        t.named(fmt) { t.nonempty(fmt); };
    }
}
```

`--filter 'formats[csv]'` selects an exact row under a matching test. `--case 0`
selects by index instead. `list` discovers functions, not runtime labels. Use
unique printable ASCII labels without spaces or brackets. `cases(n)` numbers
rows, and `each_case(table)` passes typed values. These rows have independent
outcomes, durations and JSONL/JUnit entries. They share test-local state. An
assertion ends only that row; a worker abort loses that function's remaining
rows. For millions of inputs prefer `generated`/`property`: they retain no row
records. `check_bytes(input)` shrinks by deletion within a predicate budget.

`--strict` rejects skips and tests, rows or generated iterations with no
framework checks. Declare
`expect_assertions(n)` and `expect_cases(n)` at the start; these check full
runs only. Use `context(key, value) { ... };` for lazy diagnostic context.
`bytes_equal`, `file_equal`, `unchanged(path, expected)` and `snapshot` give
first-difference offsets and hex windows. `json_equal` compares parsed JSON,
ignoring object order and preserving array order, while comparing numeric
**tokens** exactly: `1`, `1.0` and `1e0` differ, as do `-0` and `0`, and large
integers or adjacent decimals are not rounded through `f64`. It validates
original number syntax, rejects duplicate keys and nesting beyond 256, and
normalizes escaped strings. Use explicit numeric assertions or `approx` for a
tolerance. Rows store compact identities and outcomes; per-row clocks are
omitted unless `--timings`, `--verbose` or a structured report needs them.
See `examples/helpers.goose` for scoped `in_sandbox`, `preserve`, `reject`,
`invoke_in`, sibling links and `expect_files` (exact immediate entries,
including directories).

## Runner controls

* `--timeout N` sets a per-backend deadline in seconds (default 300), not a
  compiler build limit. Debug includes TinyCC startup. Commands reserve 100 ms
  for group cleanup. Processes deliberately escaping the group are not contained.
* `--fail-fast` uses one worker. `--quiet` hides passes; `--timings` or
  `--verbose` shows durations. `--keep-failed` prints and retains the failed
  invocation's scratch root. It may contain sensitive fixture data.
* Native workers prioritize previously slow functions but report in source
  order. JSONL and JUnit must use different destinations. Malformed bytes are
  rendered as `\xNN` for display, not a reversible binary serialization.
* The scanner is cached by toolchain and source content. Native builds still
  run the Goose frontend and relink dependencies. The default Linux `cc` path
  reuses only the preprocessed program's compiled object. `GOOSE_CC` or
  `GOOSE_TEST_CACHE=0` bypasses this object cache. Delete `.cache/goose/gt-*`
  and `.cache/goose/discover-*` when changing system toolchains. Never share a
  writable compiler cache with untrusted builds.
