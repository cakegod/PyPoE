# goose-test

A small Goose v2026.6 test runner. Linux x86-64, Bash, GCC and a recent glibc;
use GNU coreutils, findutils, flock and Linux 5.3+ with pidfd_open. No Python
dependencies. Use `make setup` in the framework checkout or set `GOOSE_BIN`
to a v2026.6 compiler. `GOOSE_WRAPPER` can instead point to a compatible host
wrapper (including its `compiler-path` command). Run from your project root.

## Start a project

Save this as `tests/math_checks.goose`:

```goose
import testing;

fn test_double(t: Test&) {
    t.each([0, 1, 42]) { n => t.equal(n + n, 2 * n); };
}
```

Run the launcher by path or put its directory on PATH. No config, test
registration, generated files in `tests/`, or project-specific imports needed.

```sh
goose-test                         # native, tests/*.goose
goose-test --list --format json    # lexical index, does not execute suites
goose-test double --both           # substring of suite::function
goose-test 'math_checks::test_double[2]'  # exact name and one-based row
goose-test --failed                # previously failing functions/rows
goose-test --isolation process --jobs 4 --timeout 10 --retries 1
```

The harness supplies `import testing;` and optional `import process;` package
paths. Explicit relative imports still work. `fn test_simple() { assert(true); }`
requires neither import. Built-in asserts are not counted: use `Test&` for
`--strict` (zero assertions fails), detailed comparisons, rows and fixtures.
Use process isolation for code that can abort or exit. For ordinary assertion
failures the launcher shows the matching suite source line if available (up to
240 bytes); this is not macro expansion or expression evaluation.

### Optional goose-test.conf

One literal `key=value` per line, no quoting, substitution or surrounding spaces.
Lines beginning with `#` are comments. Write defaults first, then profile
settings; later assignments win and CLI options override settings. Select
`profile.ci.*` with `--profile ci`.

```ini
path=tests
fixtures=tests/fixtures
binary.app=build/app
group.integration=database
group.migrations=database
backend=native
jobs=auto
suite-jobs=2
timeout=300
retries=0
isolation=thread
profile.ci.backend=both
profile.ci.strict=true
profile.ci.json=events.jsonl
profile.ci.junit=results.xml
```

Repeat `path` for additional **relative**, non-recursive directories. Module
basenames must be unique. Helper-only files are ignored. `--list` reports
functions, not runtime rows; compilation validates signatures. `group.SUITE`
serializes tasks sharing a resource name via a project-local lock. Use `suite`
or `process` for groups that also need to prevent concurrent functions inside
one suite. Reports replace the named files. The explicit commands below do not
read project config.

| isolation | Work unit for timeout and retries | Concurrency |
| --- | --- | --- |
| `thread` (default) | suite per backend | `suite-jobs` suites × `jobs` native workers |
| `suite` | suite per backend | `suite-jobs` suites, one worker each |
| `serial` | suite per backend | one at a time |
| `process` | native function, including all its rows | `jobs` separate processes |

Both counts default to 1. Debug runs serially within a suite. `process` builds
once per selected suite, then runs each function with private scratch space.
An incomplete exit is a `CRASH`, deadline expiry a `TIMEOUT`; both are failures
in reports and replay history. The timeout is in seconds, not a build deadline.
`--retries N` retries failed or timed-out work up to N extra times; only final
attempts enter reports. Rows never run concurrently within one function.

### Compiled test interface (v1)

```sh
bin=$(goose-test build tests/math_checks.goose)
"$bin" --list
"$bin" --list --format json
"$bin" --exact math_checks::test_double
"$bin"                             # all functions, serially
```

`build` prints a persistent, content-addressed native executable path below
`.cache/goose`. Rebuild after edits; direct execution does not check freshness.
JSON discovery returns `version: 1` and a `tests` array of objects with `name`
(`suite::function`) and `source` (display location; project discovery supplies
`suite` path instead). Other runners should supply a fresh `GOOSE_TEST_TMP`
directory and clean it up for fixture users. Set `GOOSE_TEST_SOURCE_DIR`,
`GOOSE_TEST_SOURCE_FILE`, `GOOSE_TEST_BINARY_NAME` and `GOOSE_TEST_FIXTURES`
as needed. Direct execution does not load project configuration, supervise
crashes, enforce deadlines or update replay history.

## Explicit commands (from the framework checkout)

```sh
make setup
make test
./goose-test list examples/basic.goose
./goose-test list tests/feedback/labels.goose --rows
./goose-test check examples/basic.goose
./goose-test run examples/basic.goose --debug --filter bits --seed 76 --case 0
./goose-test verify examples/commands.goose --jobs 2
./goose-test verify-many tests/feedback/counts.goose tests/feedback/labels.goose --jobs 2 --quiet
./goose-test run examples/basic.goose --json .cache/goose/events.jsonl --junit .cache/goose/results.xml
make bench
```

`check` validates the debug frontend and the native build/link; a missing C
header or symbol exits 3 before tests run. `run` defaults to native with one
worker. `verify` runs debug then native, labels output and reports `[debug]` and
`[native]`, and keeps both backends in JSONL and JUnit reports. `verify-many`
runs several suites through both backends, preserves their per-suite reports,
and prints one aggregate line. `--failed` retries recorded failures; partial
runs retain unselected failures. `--quiet` hides PASS but retains SKIP
and failure diagnostics. `--suite-jobs N` on `verify-many` runs up to N suites
concurrently (default 1), merging results in input order. Plain `list` discovers
functions without running tests. `list --rows` executes suite code, including
processes and file writes. Neither discovery nor check permits `--approve`.
Do not run two copies of the
same suite concurrently if using failure history.

## Writing a suite

```goose
import testing;
fn test_double(t: Test&) {
    t.cases(10) { i => t.equal(i + i, 2 * i, "doubling"); };
}
```

Use a module filename that is a Goose identifier, except `std`, `os`, `json` and
`goose_test_runner`, which the generated harness reserves. Top-level `test_`
declarations become direct calls; no user `main`. Discovery lexes declarations
and the compiler validates signatures. Use plain relative package imports.
Generated code is cached under `.cache/goose`. See `examples` and `tests` for
passing and negative fixtures. `tests/feedback.sh` names every regression check
by migration feedback ID.

Helpers that call an assertion or failure boundary must be generic in the test
type: `fn helper<T>(t: T&) { t.truth(true); }`. Discovery rejects a helper taking
`Test&` with an actionable error naming its file and line before the compiler's
internal boundary error appears. Suite-local helpers must also avoid ambiguous
overloads with public framework names that take the same arguments; rename local
helpers such as `less`, `entries` or `repo_root` (for example to
`assert_ordered`, `dir_entries` or `project_root`).

### Assertions and failure messages

Assertions accept an optional trailing `reason`; legacy positional
`(file, line)` overloads remain for existing suites. Each failure names the
test (including row label), source file, line, expected value, actual value and
reason. Rows add `--seed S --case I: row 'display label':`. Byte and file
comparisons report the first difference and a bounded hex window; process
failures add argv, cwd, env mode, stdout and stderr.

Built-in assertions include `truth`, `equal`, `not_equal`, `approx`, `less`,
`greater`, `in_range`, `contains`, `excludes`, `starts_with`, `ends_with`,
`empty`, `nonempty`, `exists`, `absent`, `bytes_equal`, `json_equal`,
`file_equal`, `unchanged`, `same_file`, `contains_item`, `excludes_item`,
`is_false`, `is_some`, `is_none`, `require_some`, `file_exists`, `dir_exists`,
`same_items`, `same_set`, `sorted`, `unique`, `same_multiset`, `expect_entries`, `fail`, `skip`, `pending`,
`xfail`, `expect_assertions` and `expect_cases`. `t.fail(reason)` records one
assertion only when reached. Prefer `t.truth(ok, reason)` to a fail-only guard.

Bare `return` inside a `named`, `cases`, `context` or `generated` callback still
fails with `incomplete callback: bare return escaped row '<label>'`; use
`t.skip(reason)` for an unrun case or `t.done_row()` for an
approved early exit. `t.skip` keeps the skip reason. `t.pending(reason)` records
a pending outcome; `t.xfail(reason) { ... };` marks a failing expectation as
pending and an unexpected pass as an XPASS failure. Pending is never counted as
passed and appears separately in JSONL/JUnit.

## Fixtures, links and snapshots

`import testing` provides directory and file helpers without importing
`process`. `t.temp_dir()` reuses one directory per test; `t.sandbox()` creates a
fresh directory per call. `verify` never reuses a directory between backends.
Helpers:

- `write_fixture(root, relative, data)` writes a file, creates parent
  directories without following symlinks beneath the root, and replaces files
  atomically rather than truncating linked targets. It is a convenience for
  trusted tests, not an OS security boundary.
- `make_fixture_dir(root, relative)` creates an empty directory tree.
- `fixture(root, relative, data)` writes and returns the full path.
- `copy_fixture(relative, root, destination)`, `read_fixture(relative)` and
  `fixture_path(relative)` resolve `relative` from the suite's source directory.
  `suite_root()` returns that directory; `repo_root()`/`repo_path(relative)`
  resolve from `GOOSE_TEST_REPO` (or the wrapper's repository root).
- `embed_fixture(relative)` reads a suite-relative fixture at runtime.
- `entries(root)`, `entry_names(root)` and `expect_entries(root, names)` list or
  compare immediate entries, including empty directories.
- `symlink_path(target, link)` and `hardlink_path(target, link)` create links
  for arbitrary paths and return the link path; `same_file(left, right)` checks
  device and inode. Static `Sandbox` helpers (`put_fixture`, `link`, `preserve`,
  `entries`, `expect_files`) remain available for scoped sandbox tests.

Goose's `embed_file` is a compile-time intrinsic: it takes a string literal (or
a `let`/`const` global initialized with one) and resolves it relative to the
source file containing the call. A cross-module helper cannot accept a path
argument and redirect `embed_file`; the compiler reports `embed_file takes a
string literal, or a let or const global initialized with one`. `embed_fixture`
therefore performs a runtime read from the suite directory. If a compiled
binary must work outside the checkout, call `embed_file("literal/path")` in the
suite file itself, relative to that file. This limit is enforced by Goose, not
a missing framework feature.

`t.snapshot(actual, path, reason)` compares bytes. Without approval it never
writes: a missing file fails with the expected file and actual size, and a
changed file reports the first difference and hex windows. `--approve` on `run` or `verify` creates or atomically updates the file, prints the diff
with `SNAPSHOT CREATED`/`SNAPSHOT UPDATED`, counts `approved`, and appends the
path to `.cache/goose/history/<suite>.approved` through the wrapper.

## Rows, labels and filtering

`t.named(label) { ... };` accepts real display labels, including spaces and
punctuation. Row IDs are canonicalized as percent-encoded printable IDs for
runner/filter/report use, while failure messages keep the display label.
Duplicate labels in one test get unique IDs `dup`, `dup#2`, ...; `list --rows`
prints the canonical IDs. `t.named_id(id, label)` selects an explicit ID.
`t.cases(n) { i => ... };` numbers rows; multiple tables in one test share a
global row/`--case` number, while the callback argument is the local offset
(`0..n-1`) in its own table. `t.each_case(items)` and `t.each_case_named` pass
typed values.

Use `--filter test` for a function substring, or `--filter 'suite::test_name[id]'`
to replay exactly one listed row. Named decimal labels use `@` (e.g. `[@1]`);
`[1]` selects a numeric row. `[dup]` matches only the first occurrence; `[=dup]`
selects all display labels `dup`. `[Ice Nova]` remains shorthand for `[=Ice Nova]`.
A selector like `[seed=12,case=1]` replays the generated input.

Rows inside one test run serially and share test-local state; workers
parallelize test functions. For large independent tables, split rows into
separate `test_*` functions and use native `--jobs`. This function-partition
convention is the supported parallel model and is measured by
`tools/benchmark.sh` (Linux x86-64 development VM with `/bin/sleep 0.25` rows:
one function with 4 rows under `--jobs 4` = 1411 ms; four functions under
`--jobs 4` = 950 ms; four functions under `--jobs 1` = 1392 ms).

## Properties and shrinking

`--seed N` fixes deterministic generation; output reports `--seed` and summary
`seed=N`. `property(n) { r => ... };` exposes `rng`/`rand_u64`, and
`property_pair(n, a_low, a_high, b_low, b_high)` supplies two bounded integers
with context keys `a` and `b`. Property iterations are counted as `iterations`
and assertions, not as emitted row outcomes; they stop at the first failure and
`--failed` replays recorded `seed`/`case` failures.

Shrinking helpers:

- `integer_property(n, upper)` shrinks nonnegative integers by binary search for
  **monotone** predicates only.
- `check_int_boundaries(low, high)` runs deterministic boundary values
  (`low`, `low+1`, `-1`, `0`, `1`, `high-1`, `high`) inside the range.
- `check_int_range(n, low, high, budget = 4096)` generates bounded integers,
  finds a counterexample, and shrinks toward `low`. When the distance from
  `low` fits the budget, it scans exhaustively for the smallest failing value,
  so non-monotone predicates get a minimal case; larger spans use halving.
- `check_int_pair(n, a_low, a_high, b_low, b_high, budget = 4096)` shrinks two
  variables. Small domains are scanned for the lexicographically smallest
  failing `(a, b)`; larger domains shrink each coordinate toward its low bound.
- `check_bytes(input, budget)` and `check_string(input, budget)` delete chunks
  then bytes for non-monotone predicates; failures report the input size,
  minimal size and shrunk bytes. Both use the same deletion shrinker.
- `property_bytes(n, alphabet, max_len)` deterministically generates byte
  strings of length `0..max_len` from `alphabet` for parser/format properties;
  combine it with `check_bytes` to shrink a failing input.
- `check_shrink(input, budget = 256)` takes a named custom shrinker
  `Shrink(value) -> Value, bool` before the trailing predicate; it walks only
  failing candidates along that chain within the budget and reports the seed,
  original input and shrunk value. The shrinker returns the next candidate and
  whether to continue. Example:
  `fn toward_zero(n: i64) -> i64, bool { if n == 0 { return 0, false; } return n - 1, true; }`
  then `t.check_shrink(9, 20, toward_zero) { n => n != 9 && n != 4 };`.

All generated/range/byte failure messages include the seed where applicable
(`--seed S --case I` or `--seed S:`), and are deterministic for the same seed
and selection.

## Processes, sandbox and diagnostics

`import process from "../process";` adds `t.command`, `t.capture`, `t.run`,
`t.expect` and sandbox helpers.

- `t.command(argv, input = "", cwd = "", timeout_ms = 10000, limit = 65536,
  environment = [])` keeps the legacy `128+signal` status encoding and returns
  `(status, stdout, stderr)`.
- `t.expect(argv)` or `t.expect(argv, opts, expected = 0, reason = "")` returns
  `(stdout, stderr)` and rejects signaled children even when `expected` is 143.
  `t.capture` and `t.run` distinguish signals as `-128-signal`. Timeout is -2,
  overflow -3. No shell is added. Use absolute executables for predictable
  resolution.
- `ProcessOptions` fields include `input`, `cwd`, `timeout_ms`, `limit`,
  `environment` and `clear_environment`. Entries overlay the inherited
  environment by default. `clear_environment: true` replaces it, even with no
  entries. Legacy `command` and `capture` replace only for nonempty entries.
  Diagnostics print variable names, not values. Use `--keep-failed` for failed
  scratch directories.
- Failure diagnostics always include full quoted argv, cwd, env mode, stdout
  and stderr size and content, including an explicit `(0 bytes)` marker. Long
  streams keep a bounded head and tail with an explicit
  `... [N bytes omitted] ...` marker; output is never silently truncated.
  `--keep-failed` prints `preserved scratch: <path>` in the failure and retains
  the scratch directory; the wrapper also reports `Preserved fixtures: <path>`.
- `t.raw_args()` returns suite arguments after the runner's `--` separator and
  `t.first_raw_arg()` returns the first or an empty string. The runner exports
  `GOOSE_TEST_SUITE_ARGC`, so `raw_args` uses the trailing count and never
  depends on the fixed runner argument layout.

Sandbox lifetime and link helpers are described under fixtures above.
`examples/helpers.goose` shows scoped `in_sandbox`, `preserve`, `reject`,
`invoke_in`, sibling links and `expect_files`.

## Runner controls, reports and counts

- `--timeout N` sets a per-backend deadline in seconds (default 300), not a
  compiler build limit. Debug includes TinyCC startup. Commands reserve 100 ms
  for group cleanup. Processes deliberately escaping the process group are not
  contained.
- `--fail-fast` uses one worker. `--quiet` hides PASS lines; `--timings`
  or `--verbose` shows durations. `--strict` rejects skips, pending outcomes and
  tests, rows or generated iterations with no framework checks; declare
  `expect_assertions(n)` and/or `expect_cases(n)` at the start (checked on full
  runs only).
- `--allow-skipped` permits a run whose only outcomes are skipped/pending
  (exit 0). Without it a skipped-only or pending-only run exits 4 and prints
  `UNRUN: no passing outcomes`; `--fail-on-skipped` exits 1 when any
  skip/pending exists. Exit codes: 0 pass, 1 test failure or fail-on-skipped, 2
  usage/report configuration, 3 compile/link/check failure, 4 unrun
  (skipped/pending only), 124/137 timeout or forced kill.
- `--failed` replays recorded failures from
  `.cache/goose/history/<suite>.failed`; partial runs retain unselected failures.
  `--approve` enables snapshot creation/update and approval history.
- JSONL has one object per emitted outcome with `name`, `label`, `status`
  (`pass`, `fail`, `skip`, `pending`), `iterations`, `ns`, `message`, plus one
  final `{"type":"summary",...}` per backend with `passed`, `failed`, `skipped`,
  `pending`, `approved`, `functions`, `iterations`, `assertions`, `seed`,
  `suite` and `label`. JUnit has one `<testcase>` per emitted outcome (same
  counts), `<testsuite tests=... failures=... skipped=... pending=... approved=...
  functions=... iterations=... assertions=... suite=... label=...>`. `verify`
  writes both labeled backends into JSONL and a `<testsuites>` wrapper in JUnit.
  `verify-many` writes all per-suite/per-backend reports in requested suite
  order and prints one `aggregate:` line. If a backend fails before running
  (compile, preflight or timeout), it prints a labeled failed boundary, counts
  one failure, and adds a matching summary JSON line and JUnit testcase so
  aggregate counts still equal the per-suite boundaries.
- Count meanings: `functions` is the number of `test_*` functions and equals
  plain `list` lines; emitted outcomes (`passed + failed + skipped + pending`)
  equal `list --rows` lines; `iterations` counts row/check/property iterations
  separately (row outcomes also increment iterations; property iterations are
  counted but not emitted as passed rows); `assertions` counts framework checks
  including explicit `t.fail`. `check` validates both debug frontend and native
  build/link; it does not execute tests. All commands use one canonical
  percent-encoded row ID and the same suite label (`debug`/`native` under
  `verify`, or `GOOSE_TEST_LABEL_OVERRIDE` during `verify-many`).
- `tests/feedback.sh` covers the framework regressions in
  `docs/plans/goose-test-feedback.md`; `make test` runs it with `check.sh`,
  `hostile.sh` and `cache.sh`. The scanner is cached by toolchain and source
  content. Native builds run the Goose frontend and relink dependencies; the
  default Linux `cc` path reuses only the compiled object for an unchanged
  preprocessed program. `GOOSE_CC` or `GOOSE_TEST_CACHE=0` bypasses this object
  cache. Delete `.cache/goose/gt-*` and `.cache/goose/discover-*` when changing
  system toolchains. Never share a writable compiler cache with untrusted
  builds. `tools/benchmark.sh` measures cold/warm native builds and the
  row-vs-function partition; measured cold native build+run = 2112 ms and warm
  runs = 389/369/403 ms on this VM. Timings are local observations, not portable
  promises.

## Benchmarks

`make bench` runs the assertion microbenchmark and `benchmarks/runner.sh`:
named/indexed/generated scaling, failed-row replay, worker success/crash loads,
cold/warm builds, a real project suite (`goose/tests/description.goose` when
present), large JSON/binary failures and tiny process capture with default
versus small buffers. Use `BENCH_RUNS=1` for a quick pass. `make bench` is not
part of `make test`; compare locally, timings are not promises.

Design boundaries: rows in one test share state and run serially (use the
function-partition convention for workers); Goose function values are
compile-time only, so custom shrinking uses compile-time callback chains
(`check_shrink`, `property_bytes`) rather than stored callbacks; process and
runner support target Linux/POSIX x86-64. Measured snapshots, build timings and
benchmark rows are recorded in [docs/plan.md](docs/plan.md).
