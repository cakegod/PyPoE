# PyPoE goose-test plan and verification contract

This is the project-facing plan for the vendored test framework at
`tools/vendor/goose-test`. The framework API reference is
[`tools/vendor/goose-test/README.md`](../../tools/vendor/goose-test/README.md);
its design history is in
[`tools/vendor/goose-test/docs/plan.md`](../../tools/vendor/goose-test/docs/plan.md).
The migration pain points and their fixed commit lines are recorded in
[`docs/plans/goose-test-feedback.md`](goose-test-feedback.md).

## Prerequisites (Linux x86-64)

- Bash, GCC, GNU Make, GNU coreutils/findutils, `flock`, glibc and Linux 5.3+
  with `pidfd_open`.
- Goose v2026.6 is installed by `make setup` under `.cache/goose/`; set
  `GOOSE_BIN` to an existing v2026.6 compiler if needed.
- C-linked native suites need ICU, Brotli and OpenSSL 3 development headers and
  libraries (`pkg-config --modversion icu-uc libbrotlidec libcrypto`). On Ubuntu:
  `sudo apt install git build-essential curl libicu-dev libbrotli-dev libssl-dev`.
  Missing headers are a compile/link failure (exit 3), never a skipped pass.
- Optional Parquet suites need the Arrow/Parquet C++ development packages and
  `make reference` (`uv sync --locked --all-extras`); `PYPOE_TEST_PARQUET`
  points at the built adapter.
- No Python is needed for the native build, `make check`, `make test`,
  `make test-framework`, `make lint` or the focused wrapper commands below.

## Commands from the repository root

```sh
make setup
make check
make lint
make test-lint
make test-framework
make build
make test
make verify
```

`make setup` installs the pinned compiler and builds `goose-lint`.
`make check` formats/checks the CLI, benchmarks and tests; framework suites use
`tools/goose-test check`, which validates both the debug frontend and the native
compile/link. `make lint` runs `goose-lint --deny-warnings goose`.
`make test-lint` and `make test-framework` run the vendored tool regression
suites with the same compiler. `make build` builds `.cache/goose/pypoe`.
`make test` checks, builds, builds the standalone parser helper
`.cache/goose/arguments`, then runs every `goose/tests/*.goose` suite through
`tools/goose-test verify-many` (debug then native), with ordered aggregate
reports `.cache/goose/tests.jsonl` and `.cache/goose/tests.xml`. Set
`GOOSE_TEST_SUITE_JOBS` (default 1) to bound concurrent suites and
`GOOSE_TEST_JOBS` (default 2) for native workers per suite. Build the current
CLI before integration tests: a stale binary can reject valid options. See the
[API guide](../../tools/vendor/goose-test/API.md) and [migration status and
measurements](goose-test-feedback.md).
`make verify` runs linting, both tool suites and `make test`.

Focused native test commands:

```sh
tools/goose-test list goose/tests/description.goose
tools/goose-test list goose/tests/description.goose --rows
tools/goose-test check goose/tests/description.goose
tools/goose-test run goose/tests/description.goose --debug --case 0
tools/goose-test run goose/tests/description.goose --native --filter test_descriptions --seed 7 --json .cache/goose/description.jsonl --junit .cache/goose/description.xml
tools/goose-test verify goose/tests/description.goose --jobs 2 --quiet
tools/goose-test verify-many goose/tests/description.goose goose/tests/table_paths.goose --jobs 2 --quiet
```

`run` defaults to native with one worker; `--debug` uses TinyCC.
`verify` runs debug then native and labels output/summaries/reports `[debug]` and
`[native]`. `--quiet` hides PASS lines but keeps skips, failures and both
summaries. `list` lists `test_*` functions; `list --rows` lists emitted row
outcomes (canonical row IDs) plus function-only outcomes. `verify-many` keeps
per-suite reports in requested order and prints one aggregate line; a backend
that fails before running gets a labeled failed boundary, one failed count and a
matching summary JSON line and JUnit testcase.

Optional modes and diagnostics:

```sh
tools/goose-test run goose/tests/translation_cases.goose --filter test_decimal_format --allow-skipped
PYPOE_DECIMAL_FORMAT=1 tools/goose-test run goose/tests/translation_cases.goose --filter test_decimal_format --allow-skipped
tools/goose-test run goose/tests/description.goose --strict --keep-failed --timeout 60
tools/goose-test run goose/tests/description.goose --filter 'test_descriptions[0]'
tools/goose-test run goose/tests/description.goose --native --case 0 --seed 7
```

Suite arguments after `--` reach `t.raw_args()`/`t.first_raw_arg()` (tested in
the framework fixture):

```sh
tools/goose-test verify tools/vendor/goose-test/tests/feedback/args.goose --jobs 2 -- alpha 'beta gamma'
```

Run framework checks directly with:

```sh
make -C tools/vendor/goose-test test
(cd tools/vendor/goose-test && ./tools/benchmark.sh)
```

`GOOSE_BIN="$(tools/goose compiler-path)" BENCH_RUNS=1 make -C tools/vendor/goose-test bench`
runs the framework's own benchmark script. `tools/benchmark.sh` measures cold/warm native builds and the
row-vs-function partition. Measured output on this Linux x86-64 development VM
(2026-12-23; one observation, not a promise):

```text
cold native build+run        2112 ms
warm native run 1            389 ms
warm native run 2            369 ms
warm native run 3            403 ms
4 rows, 1 function --jobs 4  1411 ms
4 functions, --jobs 4        950 ms
4 functions, --jobs 1        1392 ms
```

Rows inside one test are serial; split independent tables into `test_*`
functions to use native workers.

## Wrapper contract

`tools/goose-test` changes to the repository root and sets:

- `GOOSE_WRAPPER=$PWD/tools/goose` — the project compiler wrapper;
- `PYPOE_TEST_REPO=$PWD` — repository root used by `repo_root()`/`repo_path()`;
- `PYPOE_TEST_PARQUET=$PWD/.cache/goose/pypoe-parquet.so` — optional Parquet
  adapter path for `local_client` checks;
- `GOOSE_TEST_JOBS` (default 2) — native worker count used by
  `tools/ci/goose-tests.sh`/`make test`.

Suite paths are relative to the repository root. Running the vendor script
directly without these variables is supported for framework tests; project
suites that need repository-relative fixtures should use `tools/goose-test` or
set `PYPOE_TEST_REPO`/`GOOSE_WRAPPER` themselves.

## Environment gates (M17)

Missing prerequisites skip with an explicit reason that names the game and
variable. A skipped-only or pending-only selection exits 4 and prints `UNRUN`
unless `--allow-skipped` is given; `--fail-on-skipped` makes skips/pending fail.
Each list variable is **newline-separated**; blank lines are ignored, and one
path works without a newline. Do not put multiple roots in one colon/comma path.

| Variable | Game / use | Meaning |
| --- | --- | --- |
| `PYPOE_TEST_CLIENT` | PoE 1 | Canonical PoE 1 client directory for `workflows::test_local_items` (45 local item exports) and `arguments::test_modifiers`. |
| `PYPOE_DATA_DIR` | PoE 1 only | Backwards-compatible alias: `tools/ci/goose-tests.sh` exports `PYPOE_TEST_CLIENT=$(realpath "$PYPOE_DATA_DIR")` when `PYPOE_TEST_CLIENT` is unset. Never use it for PoE 2. |
| `PYPOE_TEST_POE2_CLIENT` | PoE 2 | Newline-separated PoE 2 client roots for `skills::test_local_client` and `uncut_source::test_external_client`. |
| `PYPOE_ARGUMENT_TOPICS` | CLI arguments | Newline-separated topic names for `arguments::test_external_topics` indexed-selection checks. |
| `PYPOE_CLIENT_ROOT`, `PYPOE_CLIENT_GAME`, `PYPOE_CLIENT_PATCH`, optional `PYPOE_CLIENT_CORE=1` | External client validation | `client::test_external_client` / `arguments` external validation inputs. |
| `PYPOE_GEM_FORMAT_PATHS` | Gem format roundtrip | Newline-separated external `.wiki` paths for `gem_format::test_roundtrip_paths`. |
| `PYPOE_TRANSLATION_PATHS` | Descriptions | Newline-separated external description paths for `translations::test_external_paths`. |
| `PYPOE_DECIMAL_FORMAT=1` | Legacy decimal mode | Enables `translation_cases::test_decimal_format`; the legacy expectation is `pending`/`xfail` (expects `"2"`, implementation returns `"3"`), never passed. |
| `PYPOE_REPLAY`, `PYPOE_PARITY` | Replay parity target | Used by `make parity` with `goose/tests/replay.goose` and `goose/tests/fixtures/replay/parity.tsv`. |
| `GOOSE_BIN`, `GOOSE_CC`, `GOOSE_TEST_CACHE`, `GOOSE_TEST_JOBS`, `GOOSE_TEST_LABEL_OVERRIDE` | Runner/compiler | Compiler override, native object cache bypass, cache toggle, worker count, and report label override. |

Example opt-in invocations (blocked in the cloud workspace until the C headers
and compiled CLI exist; see below):

```sh
PYPOE_TEST_CLIENT=/games/poe1 tools/goose-test run goose/tests/workflows.goose --filter test_local_items
PYPOE_TEST_POE2_CLIENT=$'/games/poe2-a\n/games/poe2-b' tools/goose-test run goose/tests/skills.goose --filter test_local_client
PYPOE_ARGUMENT_TOPICS=$'item\nmap' tools/goose-test run goose/tests/arguments.goose --filter test_external_topics
PYPOE_DECIMAL_FORMAT=1 tools/goose-test run goose/tests/translation_cases.goose --filter test_decimal_format
```

The standalone parser helper for `arguments` examples is built by `make test`
with:

```sh
tools/goose build goose/tests/support/arguments_cli.goose --offline -o .cache/goose/arguments
```

## Embed and fixture path rule (M13)

Goose's `embed_file` is a compile-time intrinsic. It accepts only a string
literal (or a `let`/`const` global initialized with a literal), resolved
relative to the source file that contains the call. A cross-module helper
cannot take a runtime path and redirect it. The compiler error, reproduced with
Goose v2026.6, is:

```text
embed_probe.goose:1: error: embed_file takes a string literal, or a let or const global initialized with one
fn embed_fixture(path: u8[:]) -> u8[:] { return embed_file(path); }
```

Therefore a dynamic compile-time embed helper **cannot exist in Goose**.
`t.embed_fixture("data.txt")` reads a suite-relative fixture at runtime from the
suite source directory; `t.fixture_path`, `t.read_fixture` and `t.copy_fixture`
use the same root. If a compiled binary must run outside the checkout, call
`embed_file("literal/path")` directly in the suite file (as
`goose/tests/arguments.goose` and `translation_cases.goose` do), relative to
that file. `goose/tests/support/arguments_cli.goose` changes the literal path
when moved (`embed_file("../../data/default-build")`).

## Historical migration snapshot and feedback verification

- Suite files: 52 under `goose/tests/`; test functions: 184.
- Runnable in the cloud workspace: 33 suites, 117 functions, both debug and
  native backends: **928 passed, 0 failed, 4 skipped, 833 iterations per
  backend**. Three skips are opt-in env gates:
  `gem_format::test_roundtrip_paths`, `translation_cases::test_decimal_format`,
  `translations::test_external_paths`; the fourth is
  `catalog_client::test_catalog_client` (needs the native CLI).
- Catalog pending case: `tests/unit/wiki/poe2/test_catalog.py::test_lua_query_uses_real_shards_and_preserves_null_zero_and_false` remains unported because this cloud workspace has no `lua` executable; all catalog builder cases are ported.
- Environment-blocked, compile-checked only:
  - 12 C-linked suites / 36 functions (`arguments`, `articles`, `client`, `gems`,
    `item_rules`, `reader_properties`, `removals`, `review`, `skills`,
    `stat_render`, `storage`, `uncut_source`): `/usr/include/unicode/ustring.h`
    and `/usr/include/brotli/decode.h` are absent (exact sources:
    `goose/unicode.c`, `goose/gems/gems.c`, `goose/storage/codec.cpp`).
  - 7 process-dependent suites / 31 functions (`cli`, `local_client`, `replay`,
    `tables`, `unique`, `validation`, `workflows`): require the built
    `.cache/goose/pypoe`; `make build` fails on the missing headers. `cli`
    `@parse` rows and validation narrow help also need `.cache/goose/arguments`.
- `make check` now truthfully fails in this cloud workspace on the C-linked
  suites' native link/compile checks (exit 3 with an explicit
  `Native compile/link failed` message), instead of passing while `list`/`verify`
  fail later. With the documented prerequisites installed, it checks all 48
  suites plus `support/arguments_cli.goose`.
- Framework regression coverage lives in
  `tools/vendor/goose-test/tests/feedback.sh` and fixtures under
  `tools/vendor/goose-test/tests/feedback/`; each block names B1-B4, M1-M17 or
  m1-m7. m8-m9 are open API limitations logged during the catalog-builder
  port. The framework `make test` runs `check.sh`, `hostile.sh`, `cache.sh`
  and `feedback.sh`.
- Feedback point map (B1-B4, M1-M17 and m1-m7 fixed in the framework or
  documented contract; m8-m9 open):
  - B1 `process.goose` collision wrapper + `feedback/process.goose`; B2-B4
    `feedback/imports.goose` and `feedback/lib/lib.goose`.
  - M1 `tests/feedback/args.goose`; M2 `failcount.goose`; M3
    `messages.goose`; M4/M5 `assertions.goose`, `assertions_fail.goose`,
    `fixtures.goose`; M6 `env.goose`; M7 `diagnostics.goose`; M8
    `labels.goose`, `labels_fail.goose`; M9 `counts.goose`; M10/M11/M14/M16
    in `feedback.sh`; M12/M17 `env_gate.goose`; M13 `fixtures.goose` and the
    embed probe above; M15 `properties.goose`, `shrink_fail.goose`.
  - m1 `cases.goose`; m2 `snapshot.goose` (`--approve` diff/approval history);
    m3 `assertions.goose`/`assertions_fail.goose`; m4 `row_return.goose`; m5
    `bench/rows.goose`, `bench/split.goose` and `tools/benchmark.sh`; m6
    `verify-many` and benchmark measurements; m7 `pending.goose`, `xpass.goose`
    and `goose/tests/translation_cases.goose`.

## Cloud verification limits

This workspace has no `/usr/include/unicode/ustring.h` or
`/usr/include/brotli/decode.h`, so `make build` and the 12 C-linked suites
cannot link, and the 7 process-dependent suites cannot run because
`.cache/goose/pypoe` is absent. Any environment-gated command that depends on
those suites or on real game roots is reported as not verified in the cloud; the
synthetic `env_gate.goose` and `translation_cases` checks cover the framework
and legacy pending contract without game data. Attempts on 2026-12-23:
`workflows` with `PYPOE_TEST_CLIENT` failed at process launch (missing
`.cache/goose/pypoe`), `skills` and `arguments` failed native compile for the
missing headers, `local_client` failed at process launch, the helper build
failed for `unicode/ustring.h`, and `make verify` passed lint/test-lint/
test-framework then stopped at `make check` in `make test` on the 12 native
link failures.

## Using the standalone project interface

After preparing the same native dependencies, CLI and arguments helper as CI,
`tools/goose-test` discovers `goose/tests` using the root `goose-test.conf`.
Use `tools/goose-test --list --format json` for the index, `tools/goose-test
catalog --debug` for a subset, or `tools/goose-test --profile ci` for both
backends and aggregate reports. The CI script still builds its helper and uses
explicit suite paths. Standalone projects need none of PyPoE's environment
variables. See the [portable contract](../../tools/vendor/goose-test/README.md).

Goose v2026.6 does not provide compiler declaration JSON, call expression capture
or a general test macro facility. The harness resolves bare framework imports,
lexes top-level declarations, and reads the failing suite line. Compiler-level
source spans, typed declaration discovery and propagation across non-generic
helpers remain upstream requests, not features of the runner.
