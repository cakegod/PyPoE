# MoonBit experiment: PyPoE table JSON writer

Experiment for Fábio: port one self-contained piece of PyPoE to MoonBit and
measure it against the Python original and the existing Goose port. All new
code is under `experiments/moonbit/`; no existing Python file was changed.

## What was ported and why

Ported piece: `write_tables` from `pypoe/table_export/json.py` — the streaming
JSON table writer, including `JsonOptions`, `_header`, `_write_rows`,
`_check_numbers`, and `can_stream_directly`.

It was chosen because it is:

- small (153 physical lines in Python, 125 non-blank/non-comment lines);
- pure: no network, no filesystem, no real game data, no dependency on the
  full DAT reader;
- full of cheap spec invariants: field references, virtual fields, row widths,
  scalar value ranges, batch boundaries, float/JSON formatting;
- already ported to Goose at `goose/tables/table_json.goose` on
  `origin/refactor/goose` (commit `0b6d8ae7`), so all three implementations can
  be compared on the same fixture.

`preview_table` is not ported; the scope is `write_tables` only.

## Layout

- `types.mbt` — domain types and validation: `Scalar`, `FieldType`, `Field`,
  `VirtualField`, `VirtualMode`, `Cell` (`Scalar` values, `CText`, `CList`,
  `CNull`), `Row`, `Table`, `SpecError`. No `Any`, no untyped maps, and every
  `match` is exhaustive.
- `json.mbt` — minimal `Json` tree, Python-compatible string escaping, and
  `format_double` (CPython `repr(float)` rules on top of MoonBit's shortest
  round-trip digits).
- `writer.mbt` — `BATCH_ROWS = 512`, `JsonOptions`, `WriteError`, header
  builders, row writer, and `write_tables`.
- `writer_test.mbt`, `internal_wbtest.mbt` — synthetic fixture tests and
  white-box float/escaping tests; doc tests live on the public API in
  `types.mbt` and `writer.mbt`.
- `bench/main.mbt` — native benchmark/parity executable (modes `count`,
  `hash`, `print`).
- `bench_python.py` — same fixture and parity modes, driving the real
  `pypoe.table_export.json.write_tables` and `JsonOptions`.
- `bench_goose.py` — writes the synthetic DAT and header bytes for Goose.
- `goose_harness/` — minimal standalone harness around an untouched copy of
  `goose/tables/table_json.goose` from `origin/refactor/goose`; it only
  supplies `TableOptions`, a trimmed `game`/`storage` stub, and C `emit`,
  `decimal`, and timer helpers. It exists because the full Goose CLI needs
  system dev headers (`libevent-dev`, `libcurl4-openssl-dev`, `libssl-dev`,
  `libpcre2-dev`, `libbrotli-dev`) that are not installed in this image.

## Spec invariants kept in types and boundary checks

`Table::new` raises a typed `SpecError` for:

- duplicate physical field names or duplicate virtual field names;
- an empty virtual field target list, or a virtual field referencing an
  unknown physical/virtual field (reference check, not `String` lookup by
  convention);
- row width different from the field count;
- a cell whose runtime kind does not match its field type;
- scalar value out of range (`byte`, `ubyte`, `short`, `ushort`, `int`,
  `uint`, and non-negative reference values).

`CNull` is allowed for nullable fields. `FieldType` is a recursive enum, so
list element types such as `ref|list|ref|string` are parsed and rendered
without stringly-typed recursion. Non-finite floats are rejected in the
writer with the exact Python error message (table, row, column), so the writer
can report the row/column instead of failing during construction.

## Toolchain

- Linux x86-64, Intel Xeon E-2386G (4 vCPU), Linux 7.0.0-38-generic.
- MoonBit: `moon 0.1.20261218 (6ec65ea 2026-12-18)`,
  `moonc v1.0.0-rc3+59b6157b9 (2026-12-22)`,
  `moonrun 0.1.20261218 (6ec65ea 2026-12-18)`.
  Installed with `curl -fsSL https://cli.moonbitlang.com/install/unix.sh | bash`.
- Python original: CPython 3.15.3 via `uv sync --locked` in `pypoe/`
  (the original needs the Python 3.15 `lazy from` syntax).
- Goose port: Goose compiler `v2026.6` in a detached worktree of
  `origin/refactor/goose`.

## Parity evidence

- `moon test` — 16 tests pass on native, wasm-gc, and wasm.
- Python original `tests/unit/table_export/test_json.py` — 8 tests pass.
- MoonBit vs Python on `count 10` and `hash 10`:
  both print `rows=10 bytes=6659 fnv1a64=55f10b80462c2d18`.
- 513 rows (crosses the 512-row batch boundary), all 8 option variants
  (`compact` × `objects` × `ascii`, with virtual fields and record length
  enabled): Python, MoonBit, and Goose outputs are byte-for-byte identical
  (36,678 to 176,716 bytes depending on variant).
- 100,000-row fixture (variant 6: pretty, objects, non-ASCII, virtual fields,
  record length): all three produce 33,036,813 bytes.

## Numbers

100,000-row synthetic fixture, default pretty/objects/virtual/record-length
options, output 33,036,813 bytes, 3 runs each. Writer time is measured inside
each implementation (median, range in brackets). Process wall and peak RSS
include fixture construction/loading: Python and MoonBit build an in-memory
row model, Goose reads the 13 MB DAT file from disk.

| Measurement | Python original | MoonBit port | Goose port (standalone harness) |
|---|---|---|---|
| Compile / check | interpreted (no build) | clean `moon check --deny-warn`: 108 ms; clean `moon build --release --target native`: 3.81 s | clean harness build: 3.16 s; warm build: 1.25 s (full CLI build blocked by missing dev headers) |
| Test loop | 8 pytest tests: 1.08 s pytest, 3.43 s process wall | 16 tests: clean 2.08 s, warm incremental 60 ms | not measured (full test suite needs full CLI build) |
| Writer runtime (100k rows) | 449 ms (315–506) | 254 ms (236–341) | 91 ms (87–96) with `fwrite` to `/dev/null`; 62 ms (61–111) with no-op sink |
| Process wall (100k rows) | 741 ms (635–802) | 297 ms (276–394) | 101 ms (100–107) |
| Peak RSS (100k rows) | 75.0 MB | 41.4 MB | 14.3 MB (includes 13 MB DAT) |
| Hand-written LOC (total / non-blank non-comment) | 153 / 125 | 1080 / 857 (`types` 395/307, `json` 278/241, `writer` 407/309) | 126 / 116 |

Additional LOC not in the table: MoonBit tests 650/597 (`writer_test.mbt`
591/548 + `internal_wbtest.mbt` 59/49); MoonBit bench driver 200/183; Python
bench driver 136 lines; Goose fixture script 129 lines.

The writer-time comparison uses each implementation's normal sink: Python and
MoonBit count UTF-8 bytes of emitted strings (a callback/string sink), Goose
writes bytes to `/dev/null`. Goose's no-op sink row isolates its writer from
even that `fwrite`.

## What MoonBit made easy

- Sum types and exhaustive matching fit the field/cell model directly:
  `FieldType::parse` and `Cell::matches_type` are compiler-checked, and adding
  a scalar kind cannot silently fall through.
- Validation belongs naturally in `Table::new`; error variants carry the
  offending table/row/column/field, and tests assert exact messages.
- The toolchain is one `moon` command with `fmt`, `check`, `test`, and
  multi-target builds. Clean `moon check` is ~0.1 s and the warm test loop is
  ~60 ms, which makes red/green cycles fast.
- Native output is small and self-contained, uses less memory than CPython on
  the same fixture, and doc tests keep API examples executable.
- Typed `suberror` values and `raise`/`catch ... noraise` make write failures
  explicit without exceptions leaking as strings.

## What hurt

- **Python-compatible JSON is not in the standard library.** Python's
  `json.dumps` options (`indent=4`, separators, `ensure_ascii`, escaping of
  0x7f and non-BMP surrogate pairs) had to be reimplemented (~278 lines
  including the `Json` tree).
- **Float formatting differs.** MoonBit's `Double::to_string()` uses different
  fixed/scientific thresholds, exponent spelling, and drops `-0.0`; the port
  needs `format_double` to rewrite its shortest digits into CPython `repr`
  rules (`e < -4 || e >= 16`, two-digit signed exponent, `1.0` not `1`,
  `-0.0`). This is the main source of extra code; Goose instead calls a small
  C++ `std::to_chars` helper in `table_io.cpp`.
- **Small 1.0-RC API frictions:** `alias`, `virtual`, and `with` are keywords
  in struct/function positions (hence `Field::make`), cross-package
  constructors need `pub(all)`, string slicing returns `StringView` and needs
  `.to_owned()`, `String.length()` counts UTF-16 code units, and `moon` here
  has no `--manifest-path` flag. None were blockers, but they cost lookup and
  adjustment time.
- **Goose comparison required a harness.** The Goose port's `table_json.goose`
  relies on namespace helpers defined in the root CLI and on C++ `emit`/
  `decimal` symbols. Building the full Goose CLI failed on missing system dev
  headers, so the benchmark uses a standalone harness with stubs; the copied
  `table_json.goose` is untouched, and `decimal` in the harness uses
  `snprintf("%.17g")`, which is exact for this fixture (quarter-step weights).
  Goose's own test suite was therefore not timed.

## Toolchain / ecosystem gaps

- No CPython-compatible JSON serialization or float `repr` in the MoonBit
  standard library, and no option-driven `json.dumps` equivalent; any project
  needing byte-for-byte parity with Python must carry its own adapter.
- Small language/toolchain rough edges around keyword collisions, visibility,
  and CLI ergonomics (`--manifest-path`, generated `.mbti` files).
- Ecosystem is young at 1.0 RC: fewer ready-made parity/formatting libraries,
  and third-party tooling is thinner than Python's or Go's.
- The Goose baseline also shows a practical non-language gap: Goose's port is
  shorter and faster largely because it delegates formatting to C++ helpers
  and stdlib writers; MoonBit's standard library has no equivalent
  `to_chars`-style helper for CPython formatting.

## Is a bigger trial worth it for PyPoE?

A **timeboxed yes**, not a full rewrite. MoonBit's type system and compile/test
loop are a good fit for a typed core such as the DAT reader/decoder or export
planners, and the native build already beats CPython on runtime and memory on
this fixture. The caveat is that parity with Python's JSON/float formatting
cost most of the port's LOC; a bigger trial should either target a component
where output formatting is not CPython-specific, or budget for a shared
parity layer. Keep Python as the reference oracle and compare against Goose on
every fixture. On this evidence, MoonBit is credible for a focused native
component, but not yet a reason to move all of PyPoE off Python.

## Reproduce

```sh
# MoonBit tests and benchmark
cd experiments/moonbit
moon test --target native
moon build --release --target native
./_build/native/release/build/bench/bench.exe count 100000

# Python original
../../.venv/bin/python bench_python.py count 100000
../../.venv/bin/python -m pytest -q ../../tests/unit/table_export/test_json.py

# Goose standalone harness (needs a Goose v2026.6 compiler)
cd goose_harness
$GOOSE build main.goose --offline -o goose_bench
../../.venv/bin/python ../bench_goose.py generate 100000 6 /tmp/goose_big
./goose_bench /tmp/goose_big/data.dat /tmp/goose_big/header.json \
  /tmp/goose_big/virtual_header.json 6 Rows100000.dat >/dev/null
```
