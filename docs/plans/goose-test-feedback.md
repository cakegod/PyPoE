# goose-test migration feedback

This log records the real pain points found while porting all native tests under
`goose/tests/` from handwritten `fn main` / `abort` programs to the vendored
`tools/vendor/goose-test` framework. The migration keeps every test case,
expected value and fixture. Production code was not changed to fit the tests.

## Current status (2026-12-23)

The original migration snapshot and reproductions below are historical. See the
[API guide](../../tools/vendor/goose-test/API.md) for preferred spellings.
Verification after fixes and reruns: **52 suites**, both debug and native, each
with **1,601 passes, 0 failures, 10 skips, 0 pending and 273,109 assertions**. The
optional rows remain visible. A wholly skipped mandatory suite remains an error;
reserve `--allow-skipped` for explicitly optional integrations. The generated
Python-to-native inventory is unchanged; framework probes aren't Python coverage.

| IDs | Status | Current contract or next step |
|---|---|---|
| B1–B3 | Fixed | Collision wrappers can expose a selected cached input, helpers are scoped and wrapper imports work. |
| M1–M8 | Fixed | Arguments, guards, typed assertions, fixture/process APIs, diagnostics and unique IDs have regressions. Use `[=label]` for all matching display names. |
| M9–M13 | Fixed | Row outcomes, skip policy, strict checks, backend reports and summary counts. Strict rejects pending and xfail too. |
| M14 | Partial | Preflight checks calls on the actual receiver. Generic helpers (including transitive helpers) remain the portable approach; no custom type checker. |
| M15–M16 | Fixed | Assertion overloads and explicit empty-ID checks. |
| m1–m3 | Fixed | Consistent summaries, explicit snapshot approval and runtime fixtures. Approval is forbidden on `list` and `check`. |
| m4 | Fixed | `done_row()` propagates through nested contexts; bare return is still an error. |
| m5 | By design | Serial rows; opt into `verify-many --suite-jobs N` for independent suites. |
| m6 | By design | Keep performance budgets in dedicated benchmarks. |
| m7 | Fixed | Use `pending` or `xfail` rather than a passing placeholder. |
| m8, m13 | Upstream | Goose root packages must declare dependencies. CLI test entry points now import formats, release and source. |
| m9 | Fixed | `is_some`, `is_none`, `require_some` work on optional references. Use `.=` to borrow a returned node. |
| m10, m11, m14 | Upstream | Retain Goose ownership and lifetime checks; no unsafe workaround. |
| m12 | Partial | Generic sandbox and process helpers pass both backends. A concrete `Suite&` containing `Test&` needed generic wrappers in validation. |
| m15 | By design | Keep mandatory coverage; identify optional integrations explicitly, not via a dummy pass. |
| m16 | Environment | Install the native development headers before building integration suites. |

### Native measurements

Linux x86-64, Goose v2026.6. Median elapsed time and median per-run peak RSS
from the vendored `benchmarks/time.c` harness, five runs of each prebuilt native
binary. Output compared byte-for-byte, including counts. These are local samples,
not CI thresholds; the host was also compiling other suites.

| Workload | Before ms / KiB | After ms / KiB |
|---|---:|---:|
| 10,000 distinct named rows, quiet | 655.71 / 3,436 | 113.96 / 4,020 |
| 200 successful `expect` calls to `/bin/true` | 222.64 / 2,660 | 142.47 / 2,724 |
| PyPoE `description` suite | 114.86 / 2,480 | 63.10 / 2,500 |

10,000 identical display labels exceeded 10 seconds before indexing; three
indexed runs took about 113–138 ms. The index trades memory for faster replay.
A separate five-run capture experiment returning resized arrays instead of
trimmed copies regressed the default 64 KiB case (60.02 → 78.64 ms, peak RSS
2,556 → 2,440 KiB); **not adopted**. On a two-suite `counts` + `labels`
verification smoke test, serial and two-worker output summaries matched
(9.48 s / 157,628 KiB vs 6.40 s / 159,316 KiB, one sample, RSS is not summed
across workers). Concurrency is opt-in.

## Original scope and verification snapshot

- Ported: 44 legacy `main` suites (all root suites now use `testing`; 52 suite
  files total, including the 4 that already used `testing`).
- Test functions after port: 184 across the 52 suites.
- Legacy checks before port: 44 legacy `main` entry points; 744 `abort(` assertion
  sites across those files. These were imperative checks without framework rows.
- Verified runnable suites: 33 suites, 117 test functions, both debug and native
  backends: **928 passed, 0 failed, 4 skipped, 833 iterations per backend**.
  Skipped are env-gated legacy modes: `gem_format::test_roundtrip_paths`,
  `translation_cases::test_decimal_format`, `translations::test_external_paths`,
  plus `catalog_client::test_catalog_client` (needs the built native CLI).
- Environment-blocked, compile-checked only:
  - 12 C-linked suites / 36 test functions: `arguments`, `articles`, `client`,
    `gems`, `item_rules`, `reader_properties`, `removals`, `review`, `skills`,
    `stat_render`, `storage`, `uncut_source`. `list`/`verify` fail because
    `/usr/include/unicode/ustring.h` and `/usr/include/brotli/decode.h` are
    absent. Exact failing C sources: `goose/unicode.c`, `goose/gems/gems.c`,
    `goose/storage/codec.cpp`.
  - 7 process-dependent suites / 31 test functions: `cli`, `local_client`,
    `replay`, `tables`, `unique`, `validation`, `workflows`. They require the
    built `.cache/goose/pypoe`; `make build` fails on `unicode/ustring.h`.
    `cli` `@parse` rows and `validation` narrow help also require
    `.cache/goose/arguments`; the helper source compiles but the executable is
    absent because the build is blocked. All 31 functions are unverified in this
    cloud workspace; an opt-in `workflows::test_local_items` invocation with
    `PYPOE_TEST_CLIENT=/games/poe1` failed when launching the absent
    `.cache/goose/pypoe` process, not with a skip.
- `make check`: format check passed and 36 suites plus the
  `support/arguments_cli.goose` helper checked cleanly. The 12 C-linked suites
  failed native compile/link with exit 3 for the missing ICU/Brotli headers, so
  the target fails as M11 requires.
- Dead legacy `tools/ci/goose-cli-tests.sh` retired; `goose/tests/runner/runner.goose`
  is retained and used by the pre-existing `local_client.goose` helper calls.
- `make lint`: passed.
- Vendored `make -C tools/vendor/goose-test test`: passed.
- `make test`: stopped at `make check` on the same 12 native compile/link
  failures, before `make build`.
- `goose/tests/support/arguments_cli.goose`: compile-checked only.

## Framework fixes made in separate commits

Three early framework fixes unblocked the port, each committed separately and
logged below as blockers. Later commits close every B/M/m feedback point and
are recorded in each point's Fixed line.

1. `fix(goose-test): avoid suite and helper name collisions` — safe mirrored
   wrapper for suites whose basename matches an imported package/module, and
   rename private `same_json` to `gt_same_json`.
2. `fix(goose-test): avoid process API name collisions` — rename `Command` to
   `ProcessOptions` and `put` to `put_fixture`; vendored README/examples/tests
   updated.
3. `fix(goose-test): only prepare wrapper for colliding suites` — scanner runs
   first and the wrapper is created only when the generated harness imports
   `goose_test_suite`; a `tests/collision.goose` regression checks relative
   imports and `embed_file` fixtures through the wrapper.

Those early fixes were followed by the full set of feedback fixes recorded in
the entries below.

## Pain points by severity

The IDs below are used in the summary table; each entry has the required fields.

| ID | Severity | Category | Entry |
|---|---|---|---|
| B1 | blocker | naming and filtering | Suite basename collides with imported package/module |
| B2 | blocker | naming and filtering | Private `same_json` collides with project helper |
| B3 | blocker | naming and filtering / awkward APIs | Process type `Command` collides with project `Command` |
| B4 | blocker | naming and filtering / awkward APIs | Process helper `put` collides with project `put` |
| M1 | major | awkward APIs | No suite `argv`/CLI entry point |
| M2 | major | missing assertions | `t.fail` is not counted as an assertion |
| M3 | major | bad failure messages | Assertions lack values and context |
| M4 | major | missing assertions | No typed collection/order/identity assertions |
| M5 | major | fixture and embed handling | Fixture/sandbox API is partial and lives in `process` |
| M6 | major | process and sandbox gaps | Nonempty process environment replaces the whole environment |
| M7 | major | process and sandbox gaps / bad failure messages | `t.expect` failures omit argv, cwd and stdout |
| M8 | major | naming and filtering | Label restrictions, duplicate rejection and hidden rows |
| M9 | major | output and report formats | `list` vs summary counts and no aggregate report |
| M10 | major | output and report formats | `verify` prints two unlabeled runs |
| M11 | major | output and report formats / exit codes | `check` passes while native C build fails |
| M12 | major | exit codes | Skipped-only runs exit 0 and hide unrun coverage |
| M13 | major | fixture and embed handling | Compile-time embed and cwd-dependent fixture paths |
| M14 | major | awkward APIs / bad failure messages | Test helpers must be generic in `t`, with an opaque error |
| M15 | major | property and shrinking gaps | Only monotone integer and byte shrinking exist |
| M16 | major | docs | Missing named plan and missing project prerequisite docs |
| M17 | major | process and sandbox gaps / docs | Env gates overloaded PoE 1/PoE 2 clients and lost multi-root/argv modes |
| m1 | minor | awkward APIs | One `t.cases` table per test |
| m2 | minor | fixture and embed handling | `t.snapshot` is read-only with no approval flow |
| m3 | minor | process and sandbox gaps | Link/same-file helpers cannot serve arbitrary paths |
| m4 | minor | awkward APIs | Bare `return` inside row callbacks is rejected |
| m5 | minor | parallelism | Rows inside one test run serially |
| m6 | minor | performance | Per-suite verification repeats build work and PASS output |
| m7 | minor | exit codes / missing assertions | No pending/xfail status for the legacy decimal case |
| m8 | minor | awkward APIs / imports | Root test suites must import every transitive package |
| m9 | minor | awkward APIs / missing assertions | `t.truth` has no optional-value truthiness |
| m10 | minor | follow-up | Root structs cannot be returned or nested, and multi-field results need a workaround |
| m11 | minor | follow-up | Closures and recursive helpers reject early exits and resizable locals |
| m12 | minor | follow-up | Generic test helpers cannot call `t.equal`, `t.sandbox` or `fail_raw` uniformly |
| m13 | minor | follow-up | New files in an existing package need a package-root import |
| m14 | minor | follow-up | Borrow checker forbids shrinking an arena while output slices refer to it |
| m15 | minor | follow-up | Cloud-gated integration suites need a synthetic passing test to verify |
| m16 | minor | follow-up | Missing C headers block storage decode paths even when pure helpers are tested |

### B1. Suite basename collides with an imported package or sibling module

- **Severity:** blocker
- **Category:** naming and filtering
- **What I tried:** Port `goose/tests/gems.goose`, `storage.goose` and
  `catalog.goose` while importing the production packages with the same names.
- **What happened:** The generated harness could not bind both the suite module
  and the imported package. `catalog` failed with “catalog is both a file of
  this package … and declared package catalog's module”; `gems` and `storage`
  had equivalent collision failures. The framework had to generate a safe
  mirrored wrapper under `$GT_BUILD/wrap/<suite-dir>/goose_test_suite.goose`
  and import that wrapper, preserving the suite/test names and fixture paths.
- **Minimal example:**
  ```goose
  // goose/tests/gems.goose
  import gems from "../gems";
  import testing from "../../tools/vendor/goose-test/testing";

  fn test_one(t: Test&) { t.truth(gems::something()); }
  ```
- **Why it hurts a real test author:** Suite files naturally live next to the
  production module they test and have the same basename. Renaming either side
  breaks the required suite identity or public package imports. Every
  same-named production package needs framework intervention.
- **Proposed fix:** Give the generated harness a reserved import binding
  distinct from the suite filename (or explicitly allow an import alias in the
  suite declaration). The smallest fix is already committed in
  `fix(goose-test): avoid suite and helper name collisions`; remove the wrapper
  workaround once the harness can bind both names natively. The follow-up
  gating commit only builds the wrapper when the generated harness needs it and
  adds `tests/collision.goose` as a wrapped-suite regression with relative
  imports and `embed_file` fixtures.
- **Fixed:** 3ded9f8e generates the collision-safe wrapper for a suite basename that matches an imported package; 3008e0f5 adds `tests/feedback/process.goose` and keeps `tests/collision.goose` in `feedback.sh`.

### B2. Private `same_json` helper collides with the project's helper

- **Severity:** blocker
- **Category:** naming and filtering
- **What I tried:** Port suites that import root project helpers (`main`) and the
  framework (`testing`) together, such as `articles`, `item_rules`, `review`,
  `stat_render` and `removals`.
- **What happened:** Compilation failed with an ambiguous call to `same_json`
  between `testing/testing.goose` and root `goose/gem_changes.goose`. The
  framework's helper was private, but its name still participated in the
  generated program's call resolution. Renaming it to `gt_same_json` fixed all
  affected suites.
- **Minimal example:**
  ```goose
  import main from "..";
  import testing from "../../tools/vendor/goose-test/testing";

  fn test_json(t: Test&) { t.json_equal("{\"a\":1}", "{\"a\":1}"); }
  ```
- **Why it hurts a real test author:** A test author cannot know which names a
  framework helper occupies in an imported package, and adding an unrelated
  project import can break compilation of a suite that previously passed.
  Private helpers must not leak into ambiguity.
- **Proposed fix:** Prefix every framework-internal top-level function/type with
  a reserved namespace (`gt_`) and add a negative regression test that imports
  a project package defining `same_json`. The rename is committed in
  `fix(goose-test): avoid suite and helper name collisions`.
- **Fixed:** 3ded9f8e renames the private helper to `gt_same_json`; 3008e0f5 adds `tests/feedback/imports.goose` with a `lib` package that defines its own `same_json`.

### B3. Process type `Command` collides with the project's `Command`

- **Severity:** blocker
- **Category:** naming and filtering / awkward APIs
- **What I tried:** Port `arguments.goose`, which imports the root CLI package and
  the process module.
- **What happened:** Compilation failed with “type name already declared:
  Command” because root `goose/commands.goose` defines `Command` and
  `process/process.goose` exported `struct Command`. Renaming the process type
  to `ProcessOptions` fixed the collision.
- **Minimal example:**
  ```goose
  import main from "..";
  import process from "../../tools/vendor/goose-test/process";
  import testing from "../../tools/vendor/goose-test/testing";

  fn test_cli(t: Test&) {
      let out, err = t.expect(["/bin/true"], process::Command {});
  }
  ```
- **Why it hurts a real test author:** `Command` is the most natural name for a
  CLI project's own command type and for a process-launch options type. Every
  CLI integration suite that imports both is blocked.
- **Proposed fix:** Export process option types with a distinctive name
  (`ProcessOptions` is now used) or namespace them. This is committed in
  `fix(goose-test): avoid process API name collisions`.
- **Fixed:** 3ded9f8e exports `ProcessOptions` instead of `Command`; 3008e0f5 compiles and runs `tests/feedback/imports.goose` with a project `Command` type.

### B4. Process helper `put` collides with the project's `put`

- **Severity:** blocker
- **Category:** naming and filtering / awkward APIs
- **What I tried:** Import `process` alongside root `main` in `arguments.goose`
  and exercise sandbox fixture code used by production `modifiers.goose`.
- **What happened:** The process helper `put(dir, path, data)` made existing
  production `put(record, field, value)` calls ambiguous; compilation failed in
  `goose/modifiers.goose`. Renaming the helper to `put_fixture` fixed the suite
  and all vendor examples/tests.
- **Minimal example:**
  ```goose
  import main from "..";
  import process from "../../tools/vendor/goose-test/process";
  import testing from "../../tools/vendor/goose-test/testing";

  fn test_fixture(t: Test&) {
      t.in_sandbox() { dir => dir.put("a", "x"); };
  }
  ```
- **Why it hurts a real test author:** Short generic helper names in an imported
  package can change overload resolution in unrelated imported production
  packages. The failure appears in production code, not in the test being
  ported, which makes diagnosis slow.
- **Proposed fix:** Prefix sandbox helpers (`put_fixture` is now used) and
  compile-test a suite that imports both root and process modules. Committed in
  `fix(goose-test): avoid process API name collisions`.
- **Fixed:** 3ded9f8e renames the fixture helper to `put_fixture`; 3008e0f5 exercises a project `put` helper in `tests/feedback/imports.goose`.

### M1. No suite `argv`/CLI entry point

- **Severity:** major
- **Category:** awkward APIs
- **What I tried:** Keep legacy opt-in modes and harness behavior for
  `arguments.goose` (`--parse-only`, `--examples`, `--modifiers`, arbitrary
  `<topic...>` indexed selection), `client.goose` (`GAME ROOT PATCH [core]`),
  `translations.goose` (file paths), `storage.goose` (`ROOT PATH` extract to
  stdout), `replay.goose` (`--blob`) and `gem_format.goose` (paths).
- **What happened:** A testing suite has `test_*` functions and cannot define its
  own `main` or read command arguments. The framework owns the executable and
  exposes no CLI argument API. I moved the non-test parser driver to
  `goose/tests/support/arguments_cli.goose` (a standalone `fn main` program),
  added env-gated tests for external client validation, external translation
  paths, external `gem_format` paths, arbitrary argument topics
  (`PYPOE_ARGUMENT_TOPICS`) and modifiers, and updated CI/Makefile to use the
  helper and env variables. The standalone extract/blob modes are utility modes,
  not assertion cases, and are no longer CLI entry points; the replay fixture
  README now documents the new command and the retired `--blob` inspector.
  Single-root/multi-root and PoE 1/PoE 2 env issues are recorded in M17.
- **Minimal example:**
  ```goose
  // Legacy arguments.goose shape, not accepted by testing discovery.
  fn main() {
      let routes = args();
      if routes[1] == "--parse-only" { ... }
  }
  ```
- **Why it hurts a real test author:** Existing test programs often double as
  small CLI harnesses for fixtures, debugging or parse-only checks. Authors must
  create a second executable, duplicate imports/embed paths, and invent env
  variables for every mode. There is no standard place to document or discover
  those modes; the env gates then need their own game/root contract (M17).
- **Proposed fix:** Define a supported entry-point contract for suites that need
  arguments (for example a separate generated CLI helper target or an explicit
  `t.raw_args()` API), and document env-gated opt-in conventions. At minimum,
  document that non-test harnesses belong under `goose/tests/support/` and make
  that target part of the normal project test command.
- **Fixed:** 3ded9f8e adds `t.raw_args()`/`t.first_raw_arg()` after the runner `--` separator; 3008e0f5 covers both backends in `tests/feedback/args.goose`; 98573f1b passes the trailing count in `GOOSE_TEST_SUITE_ARGC` and adds `args_empty.goose` for zero-argument selection.

### M2. `t.fail` is not counted as an assertion

- **Severity:** major
- **Category:** missing assertions
- **What I tried:** Migrate `if !ok { abort(msg); }` into framework assertions
  while keeping `--strict` useful.
- **What happened:** `t.fail(reason)` reports failure but does not increment the
  assertion/check count. A helper that only calls `t.fail` on a bad condition
  produces “no assertions” under `--strict`; every guard had to add a redundant
  `t.truth(ok)` / `t.equal(actual, expected)` after the `if !ok { t.fail(...) }`,
  and `expect_assertions` counts then depend on that duplication.
- **Minimal example:**
  ```goose
  fn check<T>(t: T&, ok: bool) {
      if !ok { t.fail("bad value"); }
  }
  fn test_one(t: Test&) {
      check(t, true);
  }
  ```
- **Why it hurts a real test author:** Explicit failure checks are assertions in
  every other framework. Requiring a second assertion call obscures intent,
  doubles expression evaluation, and makes `--strict` complain about tests that
  did check something only through `t.fail`.
- **Proposed fix:** Record `t.fail` as a framework assertion (increment the
  assertion/check counters before returning through `execute`), and keep
  `expect_assertions` counting each explicit failure as one check. Update
  `--strict` fixtures to cover a `t.fail`-only path.
- **Fixed:** 3ded9f8e records one assertion in `t.fail` before returning through the boundary; 3008e0f5 checks `tests/feedback/failcount.goose` under `--strict` with `assertions=1`.

### M3. Assertions lack values and context in failure messages

- **Severity:** major
- **Category:** bad failure messages
- **What I tried:** Replace hand-written `abort(str(...))` messages with
  `t.truth`, `t.starts_with`, `t.ends_with`, `t.contains`, `t.excludes` and
  `t.approx`.
- **What happened:** `t.truth(false)` reports only “failure: expected true”;
  `t.starts_with("item", "gem")` reports only “missing prefix”;
  `t.excludes`/`t.contains` mention only the needle; `t.approx` reports only
  “outside absolute tolerance”. Expected/actual values and the failing table
  name or row context are absent unless the author manually wraps code in
  `t.context(...)` or calls `t.fail(str(...))`. I often kept explicit
  `if !cond { t.fail(str(name, ...)) }` alongside `t.truth(cond)` to retain the
  legacy diagnostic.
- **Minimal example:**
  ```goose
  t.truth(table.width != 0);        // failure: expected true
  t.starts_with("item", "gem");     // failure: missing prefix
  ```
- **Why it hurts a real test author:** A failed assertion in a large data-table
  suite gives a source line but not the path, table, actual value or comparison
  that failed. Authors re-run with ad-hoc prints or keep duplicate guard code,
  which undermines the framework's concise style.
- **Proposed fix:** Give every assertion an optional trailing context/reason
  parameter and include bounded expected/actual values (hex for byte strings)
  in built-in messages. `t.context` is useful for scopes, but should not be the
  only way to get a useful assertion message.
- **Fixed:** 3ded9f8e makes assertion failures report test, row, file, line, expected, actual and reason while keeping legacy `(file, line)` overloads; 3008e0f5 covers each assertion in `tests/feedback/messages.goose`.

### M4. Missing typed collection, order, range and identity assertions

- **Severity:** major
- **Category:** missing assertions
- **What I tried:** Port loops that compare selected values, ordering, ranges,
  numeric counts and file identity.
- **What happened:** `contains` and `excludes` accept byte strings (`u8[:]`) only;
  there are no generic item/set/order assertions, no `less`/`greater`/`in_range`
  helpers, and no `same_file` assertion. Suites hand-write boolean loops and
  `t.truth(ok)` blocks. `expect_files` exists as a `Sandbox` method in
  `process`, while validation and workflows wrap a plain `Test&` and arbitrary
  directories in their own `Suite` struct, so each carries its own
  `entries`/`load` helpers. Validation shells out to `/usr/bin/stat -Lc
  %d:%i` to compare file identity.
- **Minimal example:**
  ```goose
  let actual = [1, 2, 3];
  // No typed equivalent of these:
  // t.contains_item(actual, 2);
  // t.same_items(actual, [1, 2, 3]);
  // t.in_range(value, 0, 10);
  ```
- **Why it hurts a real test author:** Table and format tests repeatedly assert
  membership, set equality, ordering and bounds. Hand-written guard loops hide
  which element failed and make ports longer and easier to weaken accidentally.
- **Proposed fix:** Add generic `contains_item`, `same_items`/`same_set`,
  `less`/`greater`/`in_range`, and `same_file` assertions, plus reusable
  directory-listing/tree helpers in `testing` (not only in examples).
- **Fixed:** 3ded9f8e adds typed collection/order/range/identity assertions (`contains_item`, `excludes_item`, `same_items`, `same_set`, `less`, `greater`, `in_range`, `same_file`) and directory helpers; 3008e0f5 covers pass/fail diagnostics in `tests/feedback/assertions.goose` and `assertions_fail.goose`.

### M5. Fixture and sandbox API is partial and lives in `process`

- **Severity:** major
- **Category:** fixture and embed handling
- **What I tried:** Port file-producing tests and pure format tests that need
  temporary inputs.
- **What happened:** `t.temp_dir`, `t.sandbox`, `t.write_fixture` and `t.fixture`
  are only available after importing `process`, even when no child process is
  used. Pure unit suites such as `keyvalues` import `process` and verify fine
  (the cost is the extra import/helper namespace, not C linkage), but test files
  acquire process-facing API surface just to create temporary files.
  `write_fixture` writes files and creates parents, but cannot create an empty
  directory, copy an existing repository fixture, or read a fixture by a
  suite-relative path; suites call `make_dir` and read `tests/fixtures/...`
  manually. `t.temp_dir()` reuses one directory per test while `t.sandbox()` is
  fresh per call, which is easy to confuse.
- **Minimal example:**
  ```goose
  import process from "../../tools/vendor/goose-test/process";
  fn test_files(t: Test&) {
      let dir = t.sandbox();
      // No copy_fixture, fixture_path or empty-directory helper:
      t.write_fixture(dir, "empty/file", "");
  }
  ```
- **Why it hurts a real test author:** Pure unit tests acquire a process import
  and its helper namespace just to get a temporary directory. Fixture setup is
  repeated in every suite, and empty directories need sentinel files or raw
  `make_dir`.
- **Proposed fix:** Move `temp_dir`/`sandbox`/fixture helpers into `testing` (or
  re-export them there), add `make_fixture_dir`, `copy_fixture`, `read_fixture`
  and a repository/suite-root path helper, and document the lifetime difference
  explicitly.
- **Fixed:** 3ded9f8e moves `temp_dir`, `sandbox`, `write_fixture`, `fixture`, `make_fixture_dir`, `repo_root`/`repo_path`, `suite_root`, `fixture_path`, `read_fixture`, `copy_fixture`, `embed_fixture` and entry helpers into `testing`; 3008e0f5 covers them in `tests/feedback/fixtures.goose` and `assertions.goose`.

### M6. Nonempty process environment replaces the whole environment

- **Severity:** major
- **Category:** process and sandbox gaps
- **What I tried:** Add controlled environment overrides for CLI validation and
  workflows (`LANG`, isolated `HOME`, `PYTHONIOENCODING`, `COLUMNS`,
  `PYPOE2_DATA_DIR`).
- **What happened:** `ProcessOptions.environment` replaces the parent
  environment when nonempty; it does not overlay it. Validation and workflows
  therefore reconstruct `["LANG=C.UTF-8", "HOME=...", "USERPROFILE=...",
  "APPDATA=..."]` for every child. Adding one override otherwise drops `PATH`,
  `TMPDIR`, `LANG`, locale, user variables and anything the production CLI
  expects from the ambient environment.
- **Minimal example:**
  ```goose
  let out, err = t.expect(argv, ProcessOptions {
      environment: ["PYTHONIOENCODING=ascii:strict"], // loses PATH, HOME, LANG...
  });
  ```
- **Why it hurts a real test author:** CI and production processes see an
  inherited environment. Tests that accidentally erase it behave differently
  from real invocations, and recreating a portable base environment is
  boilerplate that differs across platforms.
- **Proposed fix:** Provide an inherit-and-overlay model (for example an
  `environment` overlay plus an explicit `clear_environment` flag, or a merge
  helper). Keep the replace mode available for hermetic tests but make the
  default and failure diagnostics explicit.
- **Fixed:** 3ded9f8e makes `ProcessOptions.environment` an overlay by default and adds `clear_environment` for replacement while legacy `command` keeps replace behavior; 3008e0f5 covers all three paths in `tests/feedback/env.goose`.

### M7. `t.expect` failures omit argv, cwd and stdout

- **Severity:** major
- **Category:** process and sandbox gaps / bad failure messages
- **What I tried:** Port validation and workflow CLI cases where the expected
  failure is a specific exit code plus checks of stdout, stderr and files.
- **What happened:** On a wrong exit status, `t.expect` reports only
  `argv[0]: expected exit N, got M: <stderr>`. It omits the subcommand arguments,
  the working directory, environment overrides, and stdout. Many CLI errors
  write nothing to stderr (or write useful context to stdout), so a failed
  integration test shows only the executable path and two integers.
- **Minimal example:**
  ```goose
  let out, err = t.expect([exe, "table", "export", "Bad"], ProcessOptions { cwd: dir }, 1);
  // failure: /path/.cache/goose/pypoe: expected exit 1, got 0: 
  ```
- **Why it hurts a real test author:** Integration cases are data-driven over
  many subcommands. Without full argv/cwd/stdout, diagnosing which vector failed
  requires reproducing the invocation by hand or adding logging that pollutes
  pass output.
- **Proposed fix:** Include a bounded quoted argv, cwd, non-default environment
  keys, and stdout/stderr tails in `t.expect`/`t.capture` failure messages.
  Also point to the preserved scratch directory when `--keep-failed` is active.
- **Fixed:** 3ded9f8e always reports quoted argv, cwd, env mode, stdout/stderr sizes and content, bounded tails with an explicit omitted-byte marker, and preserved scratch with `--keep-failed`; 3008e0f5 covers the long-output and `--keep-failed` paths in `tests/feedback/diagnostics.goose`.

### M8. Label restrictions, duplicate rejection and hidden rows

- **Severity:** major
- **Category:** naming and filtering
- **What I tried:** Give named rows meaningful names from fixture data (`replay`
  has 306 named rows, `gem_format` has format names, other suites use item and
  table names).
- **What happened:** `t.named` requires unique printable ASCII labels with no
  spaces or brackets (`use printable ASCII labels without spaces` / `invalid
  case label` / `duplicate case: ...`). Fixture names with spaces or punctuation
  had to be sanitized and prefixed with a row index to stay unique (`row<id>-...`).
  `list` shows only test functions, not named rows, so valid filter strings are
  not discoverable from the runner; `--filter` matches an exact row label under a
  test (`example[row]`) or a substring test name.
- **Minimal example:**
  ```goose
  for name in fixture_names {
      t.named(name) { ... }; // fails for "Ice Nova" or duplicate fixture names
  }
  ```
- **Why it hurts a real test author:** Real fixture identifiers are not ASCII
  identifiers. Authors must invent lossy labels and indices, and users cannot
  list which row filter values exist. The generated filter syntax is an
  implementation detail leaking into test names.
- **Proposed fix:** Accept a display label separately from a slug/ID, escape or
  percent-encode arbitrary labels for filter addressing, or auto-generate
  collision-free IDs while retaining display names. Add a listing mode for row
  IDs or document a stable `row<index>-slug` convention in the runner.
- **Fixed:** 3ded9f8e percent-encodes canonical row IDs, keeps display labels, suffixes duplicates `#2`, adds `list --rows`, and matches display/encoded/numeric filters; 3008e0f5 covers labels, duplicates and filters in `tests/feedback/labels.goose` and `labels_fail.goose`.

### M9. `list` vs summary counts, and no aggregate report across suites

- **Severity:** major
- **Category:** output and report formats
- **What I tried:** Gather before/after counts and run all 48 suites.
- **What happened:** `list` reports test functions only (`description` lists 1
  test, `table_paths` lists 1 test), while `verify` reports row/iteration
  outcomes (`description`: 22 passed, 22 iterations; `table_paths`: 500 passed,
  500 iterations). The summary's `passed` field mixes test functions and row
  outcomes, so “tests passed” is ambiguous. The runner accepts one suite file
  per invocation; CI loops over files and there is no combined JSON/JUnit/summary
  for the full suite set.
- **Minimal example:**
  ```sh
  goose-test list goose/tests/description.goose   # 1 test function
  goose-test verify goose/tests/description.goose  # 22 passed, 22 iterations (twice)
  ```
- **Why it hurts a real test author and reviewer:** Migration counts, CI
  dashboards and failure triage cannot distinguish “1 test with 21 rows” from
  “22 independent tests” without reading logs. Answering “how many cases ran in
  the project?” requires custom parsing of every log.
- **Proposed fix:** Report separate counters (`functions/tests`, `rows/iterations`,
  `assertions`, `skipped`, `failed`) in human and JSON/JUnit outputs, add a
  row-listing option or counts per function, and add a multi-suite runner mode
  or documented aggregator that preserves per-suite boundaries.
- **Fixed:** 3ded9f8e separates `functions`, `iterations`, `assertions` and outcome counts in summaries, JSONL and JUnit, adds `list --rows`, `verify-many`, and keeps one count per run; 3008e0f5 checks exact agreement in `tests/feedback/counts.goose` and `feedback.sh`; 98573f1b keeps requested order in `verify-many` and adds labeled failed boundaries, failed counts and matching report entries when a suite cannot run.

### M10. `verify` prints two unlabeled runs

- **Severity:** major
- **Category:** output and report formats
- **What I tried:** Run `goose-test verify` on the 29 runnable suites to check
  both backends.
- **What happened:** `verify` runs debug serially, then native in parallel, and
  prints both runs plus two summaries with no backend labels. A suite's log
  contains the same `PASS` lines and `N passed, 0 failed, ...` summary twice.
  Parsing tools and readers can easily double-count or assume the second summary
  replaces the first.
- **Minimal example:**
  ```text
  built .cache/goose/test.XXXX/tests
  PASS description::test_descriptions[0] ...
  22 passed, 0 failed, 0 skipped; 22 iterations
  built .cache/goose/test.YYYY/tests
  22 passed, 0 failed, 0 skipped; 22 iterations
  ```
- **Why it hurts a real test author:** CI logs look like tests ran twice, and
  failures require guessing which backend produced each line. The documentation
  says `verify` runs both backends, but the output does not identify them.
- **Proposed fix:** Prefix output lines/summaries with `[debug]` and `[native]`
  (or print clear backend headers and a combined final summary), and optionally
  suppress duplicate PASS lines under `--quiet` while keeping both summaries.
- **Fixed:** 3ded9f8e labels verify output/summaries/reports `[debug]`/`[native]` and combines both backends in JSONL and JUnit instead of overwriting; 3008e0f5 checks PASS prefixes, summaries, JSONL and JUnit in `feedback.sh`.

### M11. `check` passes while the native C build fails

- **Severity:** major
- **Category:** output and report formats / exit codes
- **What I tried:** Compile-check all suites with `goose-test check` and
  `make check`, then run them with `list`/`verify`.
- **What happened:** All 48 suites and the helper passed `check` (`make check`
  exited 0), but `list`/`verify` for 12 linked suites failed later while
  compiling native dependencies (`unicode/ustring.h`, `brotli/decode.h`).
  `verify` prints a long compiler log followed by `Suite exited without
  completing`; `list` prints zero tests. This is partly an environment
  prerequisite problem, but it violates the expectation set by `check`'s name
  and README (“`check` checks both generated programs”).
- **Minimal example:**
  ```sh
  goose-test check goose/tests/articles.goose   # exit 0
  goose-test list goose/tests/articles.goose    # C compile failure: unicode/ustring.h
  ```
- **Why it hurts a real test author:** A green compile gate gives false
  confidence. Test authors cannot tell from `check` whether a suite will link,
  and CI without native headers reports failures only at execution time with a
  generic “exited without completing” marker.
- **Proposed fix:** Make `check` validate the link/native build (or add a
  clearly named `compile`/`link` check), document the C toolchain and headers
  required by project suites, and make the runner emit an explicit
  prerequisite/compile-failure status distinct from a test assertion failure.
- **Fixed:** 3ded9f8e makes `check` validate the native compile/link, stop after the first failure, exit 3, and name the suite and missing symbol; 3008e0f5 uses `tests/feedback/link_fail.goose` and verifies `make check` reports missing C headers as failures.

### M12. Skipped-only runs exit 0 and hide unrun coverage

- **Severity:** major
- **Category:** exit codes
- **What I tried:** Run `workflows::test_local_items` without game-data setup
  and consider CI behavior for missing prerequisites.
- **What happened:** `verify workflows.goose --filter test_local_items --jobs 2`
  exits 0 with `0 passed, 0 failed, 1 skipped; 0 iterations`; the skip reason
  says `PYPOE_TEST_CLIENT` is unset and the test covers 45 exports. Without
  reading the skip line, a CI job looks green while 45 cases never ran.
  `--strict` rejects skips, but it also rejects every intentionally env-gated
  skip, so it is not a usable gate for mixed suites.
- **Minimal example:**
  ```sh
  tools/goose-test verify goose/tests/workflows.goose --filter test_local_items --jobs 2
  # SKIP ... set PYPOE_TEST_CLIENT ...
  # 0 passed, 0 failed, 1 skipped; 0 iterations
  # exit status: 0
  ```
- **Why it hurts a real test author:** Prerequisite-gated suites can silently
  stop running in CI. The framework has no “unrun / missing prerequisite” exit
  status distinct from “passed with intentional skip”.
- **Proposed fix:** Add a distinct unrun/skipped exit mode or a
  `--fail-on-skipped`/allowlist option, include test/row coverage counts in the
  summary, and document that skips are a coverage gap for required environments.
  In this repo, the test and skip reason are recorded explicitly in the
  migration report.
- **Fixed:** 3ded9f8e exits 4 for skipped-only/pending-only runs with an `UNRUN` message, adds `--allow-skipped` and `--fail-on-skipped`, and reports skip/pending counts; 3008e0f5 covers all exits in `tests/feedback/env_gate.goose` and `feedback.sh`.

### M13. Compile-time embed and cwd-dependent fixture paths

- **Severity:** major
- **Category:** fixture and embed handling
- **What I tried:** Move the CLI parser driver from `arguments.goose` to
  `goose/tests/support/arguments_cli.goose`, keeping `embed_file` inputs, and
  read shared fixtures under `tests/fixtures/`.
- **What happened:** `embed_file` paths are resolved at compile time relative to
  the source file, so moving the helper required changing
  `embed_file("../../data/default-build")` to a different relative path. Shared
  fixture reads use literal paths like `tests/fixtures/...` and depend on the
  process cwd being the repository root; the wrapper sets
  `PYPOE_TEST_REPO`/`PYPOE_TEST_PARQUET` and `cd`s to the root, but a raw runner
  invocation from another cwd fails differently.
- **Minimal example:**
  ```goose
  // In goose/tests/support/arguments_cli.goose:
  embed_file("../../data/default-build") // path depends on source depth
  read_file("tests/fixtures/gem_requirements.tsv", data); // cwd-dependent
  ```
- **Why it hurts a real test author:** Refactoring a suite into a helper silently
  changes embed paths, and fixtures are not self-describing relative to the
  suite or repo root. Moving files is error-prone, especially for large embedded
  vectors.
- **Proposed fix:** Document embed path resolution next to `embed_file`, provide
  a `fixture_path("...")` / `repo_root()` helper and an `embed_fixture` helper
  resolved from the suite/source location, and make wrapper-provided env
  contracts explicit.
- **Fixed:** 3ded9f8e adds suite/repo path helpers, `read_fixture`/`copy_fixture`/`embed_fixture`, and documents that Goose `embed_file` accepts only literals resolved from the calling file; 0a8a85b3 records the compiler error showing a dynamic cross-module helper cannot exist in Goose. 3008e0f5 covers the helpers in `tests/feedback/fixtures.goose`.

### M14. Test helpers must be generic in `t`, with an opaque compiler error

- **Severity:** major
- **Category:** awkward APIs / bad failure messages
- **What I tried:** Extract shared helpers that call `t.fail`/`t.truth` from
  suite code.
- **What happened:** A helper taking `Test&` cannot call assertion/failure
  boundaries; compilation fails with
  `return from execute: no enclosing call of execute on this compile-time call path`.
  Every helper must be rewritten as `fn helper<T>(t: T&, ...)`. The README
  mentions generic helpers in passing, but the compiler error does not mention
  generics or the required signature and points into framework internals.
- **Minimal example:**
  ```goose
  fn check(t: Test&, ok: bool) {
      if !ok { t.fail("bad"); }
      t.truth(ok);
  }
  // error: return from execute: no enclosing call of execute on this compile-time call path
  ```
- **Why it hurts a real test author:** The natural helper signature (`Test&`)
  fails with an unrelated-sounding compile-time return error. Authors have to
  discover the `<T>`/`T&` idiom from existing tests or framework source.
- **Proposed fix:** Make the diagnostic actionable (update the compiler boundary
  error or add a discovery preflight check that reports “helpers using
  t.fail/t.truth must be generic in t: T&”), and put a complete helper example
  in the README.
- **Fixed:** 3ded9f8e adds the discovery preflight that rejects non-generic `Test&` helpers with file, line, called assertion and the `fn helper<T>(t: T&, ...)` fix; 3008e0f5 covers `helper_bad.goose`/`helper_good.goose` and the preflight runs once.

### M15. Property and shrinking APIs are very limited

- **Severity:** major
- **Category:** property and shrinking gaps
- **What I tried:** Assess whether deterministic parameter loops could use
  property testing for input families and byte parsers.
- **What happened:** `t.property(n)` generates random values but has no shrink
  strategy; `t.integer_property(n, upper)` only shrinks nonnegative integers by
  binary search for **monotone** predicates; `t.check_bytes(input, budget)` only
  shrinks a supplied byte array by deletion. There is no custom shrinker, no
  multi-variable shrinking, no boundary strategy API, and `generated`/`property`
  stop at the first failure. The framework plan lists these as future work, so
  the migration kept deterministic `t.cases`/`t.named` tables rather than
  converting them.
- **Minimal example:**
  ```goose
  // Only valid for a monotone failure predicate; no arbitrary shrink strategy.
  t.integer_property(100, 1000) { n => t.truth(n < 500) };
  ```
- **Why it hurts a real test author:** Parser/format tests need reproducible
  minimal counterexamples. A shrinking API that silently assumes monotonicity
  can mislead authors, and byte shrinking without type-aware generators leaves
  most structured inputs manual.
- **Proposed fix:** Implement the framework plan's type-specific shrinking,
  seed/case persistence as regression fixtures, boundary generators and
  multi-variable combinators. Until then, clearly document the monotonicity
  constraint and recommend deterministic cases or `check_bytes` for non-monotone
  predicates.
- **Fixed:** 3ded9f8e adds deterministic seed/case shrinking for bounded integers (exhaustive within budget for non-monotone predicates), multi-variable integer pairs, boundary values and string/byte deletion, with seed/case in failures; 3008e0f5 covers pass and minimal counterexamples in `tests/feedback/properties.goose` and `shrink_fail.goose`; 98573f1b adds `check_shrink` compile-time custom shrinker chains, `property_bytes` structured generation, shared deletion shrinking and their M15 fixtures.

### M16. Docs path mismatch and missing project prerequisite docs

- **Severity:** major
- **Category:** docs
- **What I tried:** Follow the migration instruction to read
  `tools/vendor/goose-test/README.md` and `docs/plans/goose-test.md` before
  starting.
- **What happened:** `docs/plans/goose-test.md` does not exist. The repository
  has `docs/plans/goose-tests.md` (Python inventory) and
  `docs/plans/goose-test-review.md` (review notes), while the vendor README links
  to `docs/plan.md`. The root README documents basic `goose-test` commands, but
  originally omitted the project-specific `PYPOE_TEST_REPO`/`PYPOE_TEST_PARQUET`
  wrapper contract, `PYPOE_TEST_CLIENT`/`PYPOE_DATA_DIR`,
  `PYPOE_TEST_POE2_CLIENT`, the helper `.cache/goose/arguments`, and C
  prerequisites (`unicode/ustring.h`, `brotli/decode.h`). `docs/plans/goose.md`
  also described legacy `fn main`/`arguments.goose --parse-only` behavior and
  an old table-test shell flow; those stale paragraphs, the replay fixture
  README, and the env documentation were updated with this change, and the dead
  `tools/ci/goose-cli-tests.sh` script was retired.
- **Minimal example:**
  ```text
  docs/plans/goose-test.md: No such file or directory
  docs/plans/goose-tests.md: Python inventory, not framework guide
  ```
- **Why it hurts a real test author:** Onboarding starts by looking for a guide
  that is not at the named path, then requires reverse-engineering wrapper env
  variables and native prerequisites from scripts. A missing prerequisite reads
  as a test failure at `list`/`verify` time.
- **Proposed fix:** Add a short pointer doc at `docs/plans/goose-test.md` (or
  update references to existing docs), add a project integration/prerequisite
  section to the root README and vendor README, and document which suites are
  env-gated and which modes are opt-in.
- **Fixed:** 0a8a85b3 adds `docs/plans/goose-test.md`, updates both READMEs and `docs/plans/goose.md` with real paths, prerequisites, wrapper/env contracts, commands, benchmark numbers and cloud limits; `feedback.sh` checks the documented facts.

### M17. Env gates overloaded PoE 1/PoE 2 clients and lost multi-root/argv modes

- **Severity:** major
- **Category:** process and sandbox gaps / docs
- **What I tried:** Replace legacy `args()[1..]` roots for `skills` and
  `uncut_source`, and PoE 1 client arguments for `workflows` and `arguments`,
  with environment variables so the migrated suites still run under optional
  game-data setups.
- **What happened:** The first port sent both games through
  `PYPOE_TEST_CLIENT`. `goose-tests.sh` maps the documented `PYPOE_DATA_DIR`
  (PoE 1) to `PYPOE_TEST_CLIENT`, while `skills` and `uncut_source` require a
  PoE 2 client at `1.0.0.5.3`; a single variable would make `make test` run
  PoE 2 checks against PoE 1 data. The old `args()[1..]` loops also accepted
  multiple roots, which a single path variable lost. The fixed contract uses
  `PYPOE_TEST_CLIENT`/`PYPOE_DATA_DIR` only for PoE 1 (`workflows`,
  `arguments`) and `PYPOE_TEST_POE2_CLIENT` for newline-separated PoE 2 roots
  (`skills`, `uncut_source`); `PYPOE_ARGUMENT_TOPICS` covers arbitrary topic
  selection. Documentation and skip messages now name the game and variable.
- **Minimal example:**
  ```sh
  # Old usage supported several explicit roots and distinct games:
  # skills.goose /root/poe2-a /root/poe2-b
  # arguments.goose item map
  PYPOE_DATA_DIR=/games/poe1 make test                  # PoE 1 only
  PYPOE_TEST_POE2_CLIENT=$'/games/poe2-a\n/games/poe2-b' tools/goose-test run goose/tests/skills.goose
  ```
- **Why it hurts a real test author:** One env name with two incompatible game
  layouts is worse than no default: a documented PoE 1 setup makes unrelated
  PoE 2 suites fail, while a PoE 2 setup breaks PoE 1 workflows. Single-path
  env gates also silently drop multi-root coverage that argv modes provided.
- **Proposed fix:** Keep one variable per game layout, validate/document whether
  it accepts a list, and add env prerequisites to the runner report so an unset
  root is visibly unrun. A real suite argv API (M1) would let opt-in roots stay
  explicit instead of reconstructed through environment strings.
- **Fixed:** 3ded9f8e adds `env_required`/`env_lines` with skip reasons naming the game and variable and documents newline lists; `a0851cbf` split the project PoE 1/PoE 2 client variables; 3008e0f5 covers missing-variable skips and multi-root parsing in `tests/feedback/env_gate.goose`.

### m1. One `t.cases` table per test

- **Severity:** minor
- **Category:** awkward APIs
- **What I tried:** Port suites that had several independent vector tables inside
  one legacy test function.
- **What happened:** Calling `t.cases` twice in the same test fails with
  `use distinct named labels for multiple tables`. Suites had to split into
  separate `test_*` functions or convert tables to `t.named` rows with hand-made
  labels.
- **Minimal example:**
  ```goose
  fn test_vectors(t: Test&) {
      t.cases(2) { i => t.truth(i < 2) };
      t.cases(3) { i => t.truth(i < 3) }; // failure
  }
  ```
- **Why it hurts a real test author:** Splitting changes test identity and
  filtering, while `t.named` loses numeric `--case` selection and adds label
  uniqueness boilerplate.
- **Proposed fix:** Allow multiple `cases` ranges in one function with distinct
  auto-generated subranges (or an optional explicit label prefix) and make
  `--filter`/`--case` addressing clear.
- **Fixed:** 3ded9f8e allows multiple `t.cases` tables per test with global row IDs and local callback offsets; 3008e0f5 covers both tables and `--case` selection in `tests/feedback/cases.goose` and `labels.goose`.

### m2. `t.snapshot` is read-only with no approval flow

- **Severity:** minor
- **Category:** fixture and embed handling
- **What I tried:** Keep golden-output comparisons while migrating snapshot
  coverage.
- **What happened:** `t.snapshot(actual, path)` only reads an existing fixture and
  fails with `cannot read snapshot: ...` when the file is missing; there is no
  update/approval flag. The framework plan lists snapshot review/approval as
  future work. Golden updates require manually editing fixture files, and a
  missing snapshot cannot be reviewed through the runner.
- **Minimal example:**
  ```goose
  t.snapshot(actual, "fixtures/out.bin"); // no --approve/--update mode
  ```
- **Why it hurts a real test author:** Updating goldens becomes a manual file
  edit with no diff review workflow, and bootstrapping a new snapshot requires
  creating an empty fixture first.
- **Proposed fix:** Implement explicit approval/update snapshots as planned,
  with visible diff review and no automatic overwrite; record the approval mode
  in test history/reporting.
- **Fixed:** 3ded9f8e adds explicit `--approve` snapshot creation/update with atomic writes, visible first-difference diffs, `approved` counts and approval history; 3008e0f5 covers missing, unchanged, rejected-change, create and update flows in `tests/feedback/snapshot.goose`.

### m3. Link and same-file helpers cannot serve arbitrary paths

- **Severity:** minor
- **Category:** process and sandbox gaps
- **What I tried:** Port validation fixtures that create a soft or hard link in
  an arbitrary temporary directory and verify that the alias resolves to the same
  inode as the source.
- **What happened:** The process module's link helpers are tied to the `Sandbox`
  type and require sibling relative names; validation needed an absolute source
  target inside its own `Suite` wrapper. It fell back to spawning
  `/usr/bin/ln -sT`/`-T` and `/usr/bin/stat -Lc %d:%i`, and comparing the output
  strings. There is no `same_file` assertion.
- **Minimal example:**
  ```goose
  let _, _ = s.test.expect(["/usr/bin/ln", "-sT", "--", linked, alias_path],
      ProcessOptions { cwd: dir });
  let a, _ = s.test.expect(["/usr/bin/stat", "-Lc", "%d:%i", alias_path],
      ProcessOptions { cwd: dir });
  let b, _ = s.test.expect(["/usr/bin/stat", "-Lc", "%d:%i", linked],
      ProcessOptions { cwd: dir });
  s.test.equal(a, b);
  ```
- **Why it hurts a real test author:** File-identity checks are common in
  storage and validation suites; shelling out to GNU coreutils makes tests depend
  on host tools and produces poor diagnostics.
- **Proposed fix:** Export path-based `symlink`/`hardlink` helpers (or make
  `Sandbox` wrappers accept absolute/source paths) and add a `t.same_file`
  assertion implemented by the process/fs adapter.
- **Fixed:** 3ded9f8e adds path-based `symlink_path`/`hardlink_path` and a `same_file` assertion; 3008e0f5 covers arbitrary sandbox paths in `tests/feedback/assertions.goose` and failure diagnostics in `assertions_fail.goose`.

### m4. Bare `return` inside row callbacks is rejected

- **Severity:** minor
- **Category:** awkward APIs
- **What I tried:** Port loops that skip remaining work for a row with an early
  `return` inside `t.named` or loops inside `t.cases`.
- **What happened:** The runner deliberately rejects a bare callback return as
  an incomplete case (`return escaped the callback` / `incomplete case`), so
  every early-exit branch had to be inverted or converted to `t.skip`.
- **Minimal example:**
  ```goose
  for item in items {
      t.named(label(item)) {
          if !applicable(item) { return; } // rejected as incomplete case
          t.truth(check(item));
      };
  }
  ```
- **Why it hurts a real test author:** Early returns are idiomatic in loops and
  helper callbacks. Inverting guards works for simple bodies but gets awkward for
  nested validation branches.
- **Proposed fix:** Keep the protection against silent incomplete cases, but
  document an approved early-exit helper (for example `t.skip` or an explicit
  `return_from_row` marker) with a clearer message showing the row label.
- **Fixed:** 3ded9f8e adds `t.done_row()`/`t.row_return()` for approved early exits and keeps bare returns as failures whose message names the row; 3008e0f5 covers both in `tests/feedback/row_return.goose`.

### m5. Rows inside one test run serially

- **Severity:** minor
- **Category:** parallelism
- **What I tried:** Use native `--jobs` for large table suites (`replay` has one
  test function with 306 named rows; `table_paths` has 500 iterations in one
  test).
- **What happened:** Native workers parallelize test functions, not rows or
  `t.cases` iterations inside a single function. One large row loop uses one
  worker for its whole duration; rows also share test-local state.
- **Minimal example:**
  ```goose
  fn test_all_rows(t: Test&) {
      for row in fixture_rows {
          t.named(label(row)) { check(row); }; // all on one worker
      }
  }
  ```
- **Why it hurts a real test author:** Suite authors must split a data table into
  multiple `test_*` functions to use multiple workers, which changes names and
  filtering. A single crash can lose the remaining rows of that function.
- **Proposed fix:** Define row-level sharding for independent named/numeric rows
  (preserving deterministic reporting), or document a recommended function
  partitioning convention and measure row-parallel workloads.
- **Fixed:** 3008e0f5 adds `bench/rows.goose`, `bench/split.goose` and `tools/benchmark.sh`; 0a8a85b3 documents the function-partition convention and measured row-vs-function numbers. Rows in one test stay serial by design; the documented function-partition convention is the supported way to use multiple native workers, which satisfies this point's proposed alternative.

### m6. Per-suite verification repeats build work and PASS output

- **Severity:** minor
- **Category:** performance
- **What I tried:** Run 29 suites through `verify --jobs 2` and inspect CI logs.
- **What happened:** Each `verify` invocation compiles/launches both debug and
  native generated programs, printing every PASS line for both; `table_paths`
  alone emits 500 PASS lines per backend (1,000 lines total). `make test` invokes
  each suite separately, so a full run repeats frontend/build setup per suite and
  produces large logs. `--quiet` can hide passes, but `verify` inherits it only
  when explicitly passed, and there is no multi-suite invocation to amortize
  setup.
- **Minimal example:**
  ```sh
  goose-test verify goose/tests/table_paths.goose --jobs 2
  # 500 PASS lines, summary, build again, 500 PASS lines, summary
  ```
- **Why it hurts a real test author:** Developers scan noisy logs for failures;
  CI machines spend time rebuilding per file and storing duplicate output. This
  was not benchmarked as a slowdown, but the repeated build/output pattern is
  directly observable.
- **Proposed fix:** Add an aggregate multi-suite runner, default CI to summary
  or `--quiet` output while retaining structured reports, and publish measured
  cold/warm build guidance rather than guessing about speed.
- **Fixed:** 3ded9f8e adds `verify-many` aggregate reports and quiet summaries; 3008e0f5 adds measured cold/warm and row-vs-function benchmarks in `tools/benchmark.sh`; 0a8a85b3 publishes the measured numbers and usage; 98573f1b orders `verify-many` output/reports and removes its no-op lock.

### m7. No pending/xfail status for the legacy decimal case

- **Severity:** minor
- **Category:** exit codes / missing assertions
- **What I tried:** Port `translation_cases` including its legacy
  `--decimal-format` opt-in mode.
- **What happened:** The default mode is preserved in `test_decimal_format` and
  env-gated by `PYPOE_DECIMAL_FORMAT=1` (default skip). Enabling it exposes the
  legacy pending expectation: the old case expects `"2"` while the current
  implementation produces `"3"`. The framework has no pending/xfail status, so
  the choices are skip (looks green), fail (blocks the suite when opting in), or
  weakening the assertion (not allowed). The assertion was kept unchanged and
  the default skip is explicit.
- **Minimal example:**
  ```goose
  fn test_decimal_format(t: Test&) {
      var enabled: u8[>..] = [];
      if !env("PYPOE_DECIMAL_FORMAT", enabled) || enabled != "1" {
          t.skip("legacy --decimal-format mode; set PYPOE_DECIMAL_FORMAT=1");
      }
      t.equal(result, "2"); // legacy pending expectation; current result is "3"
  }
  ```
- **Why it hurts a real test author:** Known-broken legacy cases cannot be
  reported separately from intentional skips or newly exposed failures. Hiding
  them as skips loses visibility; failing them blocks unrelated runs.
- **Proposed fix:** Add an explicit pending/xfail outcome with a reason that is
  reported separately in JSON/JUnit and never counted as passed. Keep the
  existing assertion until a separate production-behavior decision resolves the
  decimal-format expectation.
- **Fixed:** 3ded9f8e adds separate `pending`/`xfail` outcomes with JSONL/JUnit status, never counted as passed; 9c76c77e wraps the legacy decimal expectation in `t.xfail` without weakening the assertion; 3008e0f5 covers pending-only exits, XPASS and the project case.

### m8. Root test suites must import every transitive package

- **Severity:** minor
- **Category:** awkward APIs / imports
- **What I tried:** Port the catalog builder into `release`, which imports
  `game`, `formats` and `storage` adapters; the existing `catalog.goose` and
  `reports.goose` suites already imported `release` and used its tests.
- **What happened:** Verification failed with `release needs package game`
  until each root suite repeated direct imports for every package transitively
  referenced by `release`, even though the tests never name `game` or
  `formats`. Adding a storage adapter also forced unrelated catalog tests to
  import `storage`. Non-root packages already use relative file imports, so
  the requirement is only visible in root suite files.
- **Minimal example:**
  ```goose
  // goose/tests/catalog.goose
  import release from "../release";
  // compile error: release needs package game
  import game from "../game";       // must be repeated here
  import formats from "../formats";
  import storage from "../storage";
  ```
- **Why it hurts a real test author:** A suite that tests one package must
  mirror deep internal dependency choices of that package, and adding an
  adapter import can break unrelated suites. The error is clear, but the fix is
  boilerplate in every root test.
- **Proposed fix:** Let root suites resolve imports from imported packages, or
  report all missing package declarations together with a generated import
  block.
- **Follow-up:** The new `source` package imports `game`; `goose/tests/installation.goose` failed with `source needs the package game` until it repeated `import game from "../game";` even though the suite only calls `source` helpers. The error is clear, but the boilerplate grows with every new producer package.

### m9. `t.truth` has no optional-value truthiness

- **Severity:** minor
- **Category:** awkward APIs / missing assertions
- **What I tried:** Assert that a parsed JSON row has or lacks optional
  members using `json::member(row, "fields")`, which returns `json::Node?`.
- **What happened:** Goose accepts the optional as a condition in `if field`,
  but `t.truth(json::member(...))` has no matching overload because `t.truth`
  requires `bool`. The tests needed a local `has_json_member` helper that
  converts the optional to a condition; checking an explicit JSON `null` still
  needs `json::as_string` because the member exists.
- **Minimal example:**
  ```goose
  t.truth(json::member(row, "fields")); // error: cannot pass json::Node? as bool
  ```
- **Why it hurts a real test author:** JSON presence checks are common in
  builder tests, and every suite has to define the same optional-to-bool helper
  or write a three-line `if` around each assertion.
- **Proposed fix:** Add a `t.truth` overload for optional values that fails
  when absent, plus a distinct presence helper for JSON members.


### m10. Root structs cannot be returned or nested, and multi-field results need a workaround

- **Severity:** major
- **Category:** language / ownership
- **What I tried:** Return structured selection results (`BuildChoice`, `PinnedResult`, `PathResult`) and a `DataContext` from selection helpers.
- **What happened:** A struct with several resizable fields cannot be a non-root struct, and a `root struct` cannot be returned or nested in another type. Returning a field slice rooted in a local copy (`get_language`) was rejected. The port used non-root structs with one resizable field plus scalar flags, mutated a root `DataContext` through `init_context(ctx, ...)`, and added `copy_text` for owned string returns. Building a temporary `Region {}` also needed explicit fields (`Region { 0, 0 }`).
- **Minimal example:**
  ```goose
  root struct DataContext { ... }
  fn make_context(...) -> DataContext { ... } // cannot return a root struct
  var items = [str(base, "/x")];               // reference to temporary in array literal
  ```
- **Why it hurts a real test author:** Natural container/result types must be flattened into out-parameters and flag fields, and helpers that would return a string copy need extra ownership code.
- **Proposed fix:** Allow returning root structs by move, allow non-root structs with multiple resizable fields, and allow temporary string references to live for the enclosing statement.

### m11. Closures and recursive helpers reject early exits and resizable locals

- **Severity:** moderate
- **Category:** language / closures
- **What I tried:** Validate JSON entries in `json::each` and recursively reject duplicate keys in `unique_json`.
- **What happened:** Closure bodies cannot use `continue`, and `json::each` requires a non-optional `Node&`, so guarded lookups need an inner `if`/`guard`. The recursive duplicate-key check cannot keep a resizable local alive across the recursive call; the port checks duplicates in one inner block and recurses in a second loop. Match arms with block bodies also require a trailing comma.
- **Minimal example:**
  ```goose
  json::each(node, |entry: json::Node&| {
      if !ok { continue; } // rejected in closure
  });
  ```
- **Why it hurts a real test author:** Ordinary validation flow has to be inverted and recursive parsers need duplicated traversal loops.
- **Proposed fix:** Permit `continue`/`break` in closures, let recursive calls coexist with resizable locals that are no longer borrowed, and make match-arm block commas optional.

### m12. Generic test helpers cannot call `t.equal`, `t.sandbox` or `fail_raw` uniformly

- **Severity:** moderate
- **Category:** awkward APIs / test framework
- **What I tried:** Factor assertion and fixture setup into helpers taking `Test&`.
- **What happened:** A helper that takes `t: Test&` and calls `t.equal` must be generic `<T>(t: T&)` or the test methods are not found/monomorphized. Calling `t.sandbox()` inside a generic helper failed with `return from execute: no enclosing call of execute on this compile-time call path` from `fail_raw`; the port now allocates the sandbox in each `test_*` wrapper and passes the root path to shared helpers.
- **Minimal example:**
  ```goose
  fn check<T>(t: T&) { t.equal(1, 1); }
  fn helper<T>(t: T&) { let root = t.sandbox(); } // fails through fail_raw
  ```
- **Why it hurts a real test author:** Shared test setup is harder to write naturally and leaks fixture setup into every wrapper function.
- **Proposed fix:** Make `Test` methods usable from plain `Test&` helpers without generic forwarding, and let `sandbox`/failure paths work inside generics (or report a direct diagnostic).

### m13. New files in an existing package need a package-root import

- **Severity:** minor
- **Category:** imports / package layout
- **What I tried:** Add `goose/storage/common.goose` with `namespace storage;` and use `storage::ExtractEntry` from `goose/tests/common.goose`.
- **What happened:** Compilation failed with `unknown type: storage::ExtractEntry` until `goose/storage/storage.goose` explicitly added `import .common;`. Package files are not discovered merely by living in the package directory.
- **Minimal example:**
  ```goose
  // goose/storage/storage.goose
  import .directories;
  import .common; // required before storage::ExtractEntry exists
  ```
- **Why it hurts a real test author:** Splitting a package into focused files silently hides declarations until the package's root file imports the new file; the error names only the type, not the missing import.
- **Proposed fix:** Discover sibling files in a package directory automatically, or point the unknown-type diagnostic at the package-root import list.

### m14. Borrow checker forbids shrinking an arena while output slices refer to it

- **Severity:** moderate
- **Category:** ownership / borrow checker
- **What I tried:** Normalize Steam `libraryfolders.vdf` paths by collapsing backslash pairs directly in a shared arena while pushing slices into an output array.
- **What happened:** `arena.pop()` failed with `cannot pop arena while out is still used: what it refers to may hold a reference or slice into it (§5.1)`. The port builds each cleaned path in a local temporary buffer, appends it once to the arena, and then pushes the slice.
- **Minimal example:**
  ```goose
  fn f(arena: u8[>..]&, out: const u8[:][>..]&) {
      arena.append("x");
      out.push(arena[0..1]);
      arena.pop(); // rejected while out may hold arena slices
  }
  ```
- **Why it hurts a real test author:** Arena-style builders need separate scratch buffers or two-pass logic even when the slice is only appended at the end.
- **Proposed fix:** Allow mutation that does not invalidate already-pushed slices, or diagnose that a local scratch buffer fixes the borrow.

### m15. Cloud-gated integration suites need a synthetic passing test to verify

- **Severity:** minor
- **Category:** exit codes / workflow
- **What I tried:** Verify `goose/tests/catalog_client.goose` in the cloud where its real CLI test skips because `.cache/goose/pypoe` cannot be built (missing ICU/Brotli headers).
- **What happened:** The skip-only suite returns `UNRUN` (exit 4) unless `--allow-skipped` is passed; the cloud matrix expects rc 0 plus debug/native summaries. The port added `test_catalog_index_fixture`, a pure fixture/hash check, so the suite has one passing case and one explicit skip. That is useful coverage, but an integration-only suite would need an artificial test just to be counted.
- **Minimal example:** `tests → 1 skipped → exit 4 UNRUN` without a second passing function.
- **Why it hurts a real test author:** A suite that is correctly gated for missing cloud tools looks like a broken matrix row, encouraging filler tests.
- **Proposed fix:** Let `verify` accept an explicit allowed-skip/partial mode (or distinguish UNRUN from failed suite in the matrix) and report skipped-gated suites as valid with a clear status.

### m16. Missing C headers block storage decode paths even when pure helpers are tested

- **Severity:** major (environment blocker, not a framework defect)
- **Category:** environment / build
- **What I tried:** Port `tests/unit/game/formats/test_common.py` around `extract_to` and exercise storage helpers in cloud tests.
- **What happened:** The cloud image lacks `/usr/include/brotli/decode.h` (and ICU/OpenSSL headers), so any instantiation path that pulls in `goose/storage/codec.cpp` fails with `fatal error: brotli/decode.h: No such file or directory`. The common helpers were split into `goose/storage/common.goose` and tests avoid `decode_block`; full archive/table extraction tests remain unverified in cloud and need the headers or a prebuilt CLI.
- **Minimal example:** `goose/storage/codec.cpp:1:10: fatal error: brotli/decode.h: No such file or directory`.
- **Why it hurts a real test author:** Pure safety helpers can be tested, but any test touching the real decode path is blocked before execution; the suite cannot distinguish a missing dependency from a code failure.
- **Proposed fix:** Provide a cloud image with ICU, Brotli and OpenSSL development headers (or a supported prebuilt native CLI) so storage integration tests can run.

## Python parity follow-up: readers, search and table export

The 52-suite totals above describe the earlier framework migration, not this
batch. See [the collected inventory](goose-tests.md) for current case counts.
This batch added 27 ported cases. Python stays runnable as the reference.

- **Observing decoder work.** Python monkeypatches the decompressor. A byte-only
  comparison missed a real cache bypass across chunk boundaries. In
  `reader_properties.goose` inspect the retained ranges, then invalidate just
  the cached source blocks and read a wider range. This proves reuse without a
  test hook. The fixture depends on the packed block layout. A local native
  probe repeating the five-byte boundary read 20,000 times measured about
  415 → 250 ms median with similar peak RSS and identical assertion output;
  this is a synthetic overlap workload, not an end-to-end export benchmark.
- **Borrowing.** A temporary `table.cells(...)` cannot be the receiver of a
  method requiring `Cells&`. Bind `let cell = table.cells(...);` first. The
  same lifetime issue occurs with some temporary layout values. No casts needed.
- **Exact bytes vs. failure readability.** The Python JSON test builds virtual
  fields not present in the shipped schema and uses zero physical record length.
  The native writer now accepts resolved metadata separately. `goose-fixtures.sh`
  now stores the Python headers and exact JSON bytes (0/1/512/513 rows) in a
  Brotli fixture instead of comparing hashes. `t.file_equal` reports the first
  differing byte, line and byte column. Columns count bytes, not Unicode glyphs.
  The output transaction is process-global: keep
  these variants in serial rows, not parallel functions.
- **Partial parity isn't a port.** `open_dat` returns `base == 0` for several
  malformed inputs. The reader and localized corruption regressions cover
  rejection, but cannot distinguish Python's specific exception codes or magic
  number message. Those cases remain pending. A candidate directory was also
  incorrectly treated as a localized filename; the resolver now tries full paths.
- **Different layers.** Python request-builder tests validate inputs before
  launch. An executable rejecting similar arguments is not equivalent coverage.
  TUI interactions and live publication workflows also need corresponding
  native behavior, not a Goose wrapper around pytest.

### Translation and export selection follow-up

- Ported two explicit-path selection cases and three translation cases. For the
  keystone lookup, use the DAT fixture builder and register the table in the
  quantifier cache. This tests that `double` affects display only, not the tree
  used to look up a name, and keeps revisions and ranged inputs distinct.

### Relation indexing, translation lookups and gem audit

- **Resolved:** `ensure_index(column, true)` groups DAT null markers in one
  relation bucket, in row order. The default raw index still distinguishes
  `0xfefefefe` and `0xffffffff`. Switching modes invalidates old matches.
- **Translation fixtures:** use the minimal client for lazy item-class reads
  and synthetic Mods, Stats and ItemClasses rows for PoE 2 drop choices. Missing and ambiguous required keys are now tested directly (below).
- **Goose borrowing:** finish each fake DAT before inserting it in `GemData`,
  then construct `SkillData` once. Reinitializing a buffer after lending it to
  the aggregate is rejected. For escaped pipes, bind a new conditional slice
  rather than rebinding a caller-backed slice to local decoded storage.
- **Gem audits:** verify shared lines against complete source blocks and keep
  checking for holes beyond the visible support cap. A translated stat line
  can replace absent prose, but cannot excuse losing supplied prose. Keep the
  selected description through packing, after command redirects, support
  fallback and keyword conversion, so those operations need not run twice.

### Indexed translations and fixed-level progression

- **Recoverable lookup failures.** `lookup_slots` returns an empty buffer on
  success and a diagnostic on invalid positions, missing required keys,
  ambiguous matches or unknown choices. Discard its scratch buffers on error.
  The CLI still calls `fail` at the rendering boundary. Missing or mismatched
  client tables and invalid choice indices now return diagnostics. Retry the
  same failed family twice: neither attempt may publish a partial label list.
  Invalid text references and conflicting drop classes can still exit via
  `fail`. Bind `t.sandbox()` to a local before storing its slice in a fixture.
- **Fixture ordering matters.** Reverse client row order relative to choice
  IDs and repeat IDs across tiers. Otherwise a direct row lookup can pass
  without resolving the correct affinity or monster modifier.
- **Fixed is not ordinal.** A fixed level 14 keeps key 14 even when its
  engraving tier is 16. Verify the packed marker and requirement against the
  XP row. A level-one stat row may stand in only when it has no scaling data.
  Store an ordinal during the metadata scan rather than rebinding a borrowed
  text slice across Goose scopes (`match` is also a reserved identifier).

### DAT prefixes and sparse gem audits

- Use `checked_dat` to distinguish a missing schema (3000) from an incorrect
  stride (3002). Prefix reads must opt in and check IDs after the first row:
  the first row alone cannot reveal an incorrect stride. Prefix detection
  relies on the DAT separator, so prefer a complete schema when available.
- An isolated level 8 with no level 1 produces two review findings and no
  playable levels. Check the tier in `GemDetail.Number`, not in summary text.
- Native smoke checks (five runs, median wall time / peak RSS in KiB) had
  byte-identical test output: reader rows 4.08 ms / 2584 → 2.27 ms / 2596,
  modifier choices 4.61 ms / 7624 → 4.51 ms / 7660, minimal-client item
  classes 4.50 ms / 7852 → 4.79 ms / 7912. These short runs include startup;
  they do not establish a performance improvement.

### Large schema batches and routing

- The two bundled-schema pytest cases loop over 999 PoE 1 and 1,398 PoE 2
  tables. A named Goose row per table pinpoints failures, but the runner
  prints thousands of pass lines. Keep detailed logs in the cache and show
  failures and totals. Count the two Python cases only once in the inventory.
- Build the reference lookup once per catalogue. Compare the ordered header
  fields with the selected layout and use that same catalogue for named keys.
- The CLI option catalogue lists routes without native exporters. Parser
  acceptance alone cannot establish routing parity. Check the dispatched
  topic, game, selection and source defaults, and leave unsupported routes
  pending. In particular, item and ascendancy still lack row-range dispatch.
