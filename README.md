# goose-test

A small Goose v2026.6 test runner. Linux x86-64, Bash, GCC and a recent glibc;
process tests need Linux 5.3+ with pidfd_open. No Python dependencies.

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
uses the last completed run for that suite. Filter by substring of the listed ID.
Do not run two copies of the same suite concurrently if using failure history.

## Writing a suite

```goose
import testing from "../testing";
fn test_double(t: Test&) {
    t.cases(10) { i => t.equal(i+i, 2*i); };
}
```

Use a module filename that is a Goose identifier. Top-level `test_` declarations
become direct calls; no user `main`. Discovery lexes declarations and the compiler
validates signatures. Use plain relative package imports. Generated code is
removed on exit. See `examples` and `tests` for passing and negative fixtures.

* `equal(actual, expected)`, `truth`, `contains`, `excludes`, `fail`, `skip`
  and read-only `snapshot(actual, path)` return through a statically checked
  boundary. Framework assertion failure runs deferred cleanup. Test helpers
  that propagate assertions should be generic in `t`.
* `cases(n)` and seeded `property(n)` stop at the first failure. Reproduce
  with `--filter`, `--seed` and `--case`. `integer_property(n, upper)` shrinks
  nonnegative integers by binary search for **monotone** predicates only.
* `import process from "../process";` adds `t.temp_dir()` and
  `t.command(argv, input, cwd, timeout_ms, per_stream_limit, environment)`.
  Defaults: empty input, inherited cwd, 10000 ms, 65536 bytes, inherited env.
  Nonempty environment **replaces** the process environment. Use absolute
  executables for predictable resolution. Returns status, stdout, stderr;
  timeout -2, overflow -3, signal 128+signal. No shell is added. Scratch
  directories are scoped to a test ID; launchers remove them on exit.
* Native workers run independent stripes of tests. Expected assertion failures
  return normally. On contained abort the supervisor reports that ID and
  reschedules only unfinished cases. Debug runs serially; an actual abort there
  stops execution. Neither backend contains native faults, exit or hangs in
  the suite itself. Use `command` for those cases. Keep test stdout quiet when
  order matters. `verify` writes the native report last.
* `make bench` runs three fresh processes on the same million values and
  prints medians, range, Linux peak RSS and a checksum. Compare locally; timings
  are not portable promises.

The [implementation plan](docs/plan.md) includes future work, including named
subcases, generalized shrinking, benchmark APIs, snapshot approval and packs.

## Isolated CLI tests

`temp_dir()` reuses one test directory; `sandbox()` makes a fresh directory
per call. `verify` never reuses a directory between debug and native executions.
Use `write_fixture` for trusted synthetic data in that directory. It creates
parent directories and rejects absolute paths and dot components; it is not a
security boundary against symlinks created by an untrusted executable.

```goose
import testing from "../testing";
import process from "../process";
fn test_file(t: Test&) {
    let tmp = t.sandbox();
    t.write_fixture(tmp, "data/greeting", "hello");
    let out, err = t.expect(["/bin/cat", "data/greeting"], Command { cwd: tmp, limit: 32 });
    t.equal(out, "hello");
    t.equal(err.len, 0);
}
```

`t.expect(argv, options, expected_exit)` checks the exit code (default 0) and
returns both streams. Use `t.run(argv, options)` to check status yourself.
Test history keys omit source lines, so editing comments won't change a rerun.
A selected `--case` jumps directly to one index; nested ranges are rejected.
