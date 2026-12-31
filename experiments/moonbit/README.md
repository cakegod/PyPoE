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

### Port scope differences

- Python `_write` checks an integer callback return for short writes and
  raises `OSError`; MoonBit's callback is `(String) -> Unit`, so there is no
  short-write channel.
- Python writes through an export plan (`plan.tables`, `reader.release_rows()`);
  MoonBit takes an eager `Array[Table]` and has no row-release hook.
- Python `can_stream_directly(plan)` also checks that the plan has exactly one
  table; MoonBit's `can_stream_directly(table)` checks one table, leaving the
  single-table rule to the caller.
- The writer's output and error message match Python for valid finite input,
  and the non-finite failure leaves the same partial output (including the
  comma before the failed second batch).

## Layout

- `types.mbt` — domain types and validation: `Scalar`, `FieldType`, `Field`,
  `VirtualField`, `VirtualMode`, `Cell` (`Scalar` values, `CText`, `CList`,
  `CNull`), `Row`, `Table`, `SpecError`. No `Any`, no untyped maps, and every
  `match` is exhaustive.
- `json.mbt` — minimal internal `Json` tree, Python-compatible string
  escaping, and `format_double` (CPython `repr(float)` rules on top of
  MoonBit's shortest round-trip digits).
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

- an empty physical or virtual field name;
- duplicate physical field names or duplicate virtual field names;
- a virtual field whose name duplicates a physical field;
- an empty virtual field target list, or a virtual field referencing an
  unknown physical/virtual field (reference check, not `String` lookup by
  convention);
- virtual field cycles, including self-references; declaration order is
  independent, so forward references without a cycle are valid;
- row width different from the field count;
- a cell whose runtime kind does not match its field type;
- scalar value out of range (`byte`, `ubyte`, `short`, `ushort`, `int`,
  `uint`, and non-negative reference values).

These cover the cheap structural rejections from `Specification.validate()`
and `TableSpec.aliases()` (empty/duplicate names, physical/virtual clashes,
unknown references, virtual cycles). Python's deeper semantic checks (zip
target kinds and key/enum relations) are outside this writer slice. `CNull` is allowed for every field type
because the JSON writer has no nullability metadata; DAT missing values
serialize as JSON `null`, matching Python's tolerance of `None`. Non-finite
floats are rejected in the writer with the exact Python error message (table,
row, column), so the writer can report the row/column instead of failing
during construction.

`Table` keeps its field, virtual-field and row arrays private and
`Table::new` copies the arrays and nested list cells, so caller mutation of the
input containers cannot drift the validated invariants afterwards.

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

- `moon test` — 18 tests pass on native, wasm-gc, and wasm.
- Python original `tests/unit/table_export/test_json.py` — 8 tests pass.
- MoonBit tests include 77 double cases against CPython `repr(float)`
  (14 hand-picked in the first test plus 63 subnormal, `-0.0`, `1e-4`/`1e16`
  threshold and seeded random bit-pattern cases), escaping parity, and
  validation cases mirroring Python.
- MoonBit vs Python on `count 10` and `hash 10`:
  both print `rows=10 bytes=6659 fnv1a64=55f10b80462c2d18`.
- 513 rows (crosses the 512-row batch boundary), all 8 option variants
  (`compact` × `objects` × `ascii`, with virtual fields and record length
  enabled): Python, MoonBit, and Goose outputs are byte-for-byte identical
  (36,678 to 176,716 bytes depending on variant).
- 100,000-row fixture (variant 6: pretty, objects, non-ASCII, virtual fields,
  record length): all three produce 33,036,813 bytes.
- A second-batch non-finite failure leaves the Python-compatible partial
  suffix (`...[[511.0]],`); a failure in a later table keeps the earlier table
  and next header (`..."data":[`); both use the exact Python error message.

## Numbers

100,000-row synthetic fixture, default pretty/objects/virtual/record-length
options, output 33,036,813 bytes. Shared cloud VM timings are noisy, so the
table reports medians of 7 interleaved runs (range in brackets). Writer time
is measured inside each implementation. Process wall and peak RSS include
fixture construction/loading: Python and MoonBit build an in-memory row model
(MoonBit also deep-copies and validates it in `Table::new`), while Goose reads
the 13 MB DAT file from disk.

| Measurement | Python original | MoonBit port | Goose port (standalone harness) |
|---|---|---|---|
| Compile / check | interpreted (no build) | clean `moon check --deny-warn`: 197 ms; clean `moon build --release --target native`: 4.24 s | clean harness build: 1.82 s; warm build: 0.63 s (full CLI build blocked by missing dev headers) |
| Test loop | 8 pytest tests: 0.28 s pytest, 1.12 s process wall | 18 tests: clean 2.80 s, warm incremental 85 ms | full suite not timed (needs full CLI build); substitute standalone 8-variant parity loop: 19.2 ms (16.4–50.1), excluding fixture generation |
| Writer runtime (100k rows) | 415.0 ms (293.0–477.4) | 356.0 ms (259.0–435.0) | 123.0 ms (80.0–218.0) with `fwrite` to `/dev/null` |
| Process wall (100k rows) | 739.0 ms (582.3–825.4) | 483.3 ms (337.2–533.2) | 134.9 ms (92.1–228.1) |
| Peak RSS (100k rows) | 75.2 MB | 66.0 MB | 14.3 MB (includes 13 MB DAT) |
| Hand-written LOC (total / non-blank non-comment) | 153 / 125 | 1218 / 982 (`types` 548/448, `json` 265/225, `writer` 405/309) | 126 / 116 |

Additional LOC not in the table: MoonBit tests 886/823 (`writer_test.mbt`
754/704 + `internal_wbtest.mbt` 132/119); MoonBit bench driver 200/183; Python
bench driver 136 lines; Goose fixture script 126 lines.

The writer-time comparison uses each implementation's normal sink: Python and
MoonBit count UTF-8 bytes of emitted strings (a callback/string sink), Goose
writes bytes to `/dev/null`. The Goose test-loop cell is an explicitly labelled
substitute: 8 pre-generated 513-row fixtures (variants 0–7) are rendered by 8
harness processes, and fixture generation is excluded; Goose's own test suite
was not timed.

Why 982 MoonBit code lines vs 125 Python lines: the writer orchestration is
~309 lines; the rest is parity/validation that Python gets from its standard
library and Goose from C++/stdlib helpers (`types` validation and ownership
448 lines, Python-compatible JSON/float encoding 225 lines). Python's `json`
module, `repr(float)` and `dataclass` are not counted in its 125 lines, and
Goose's 116 lines rely on `json.goose` and `to_chars` in `table_io.cpp`.

## What MoonBit made easy

- Sum types and exhaustive matching fit the field/cell model directly:
  `FieldType::parse` and `Cell::matches_type` are compiler-checked, and adding
  a scalar kind cannot silently fall through.
- Validation belongs naturally in `Table::new`; error variants carry the
  offending table/row/column/field, and tests assert exact messages. Private
  arrays plus copied inputs keep the invariants true after construction.
- The toolchain is one `moon` command with `fmt`, `check`, `test`, and
  multi-target builds. Clean `moon check` is ~0.2 s and the warm test loop is
  ~85 ms, which makes red/green cycles fast.
- Native output is small and self-contained, uses less memory than CPython on
  the same fixture, and doc tests keep API examples executable.
- Typed `suberror` values and `raise`/`catch ... noraise` make write failures
  explicit without exceptions leaking as strings.

## What hurt

- **Python-compatible JSON is not in the standard library.** Python's
  `json.dumps` options (`indent=4`, separators, `ensure_ascii`, escaping of
  0x7f and non-BMP surrogate pairs) had to be reimplemented (~265 physical /
  225 code lines including the internal `Json` tree).
- **Float formatting differs.** MoonBit's `Double::to_string()` uses different
  fixed/scientific thresholds, exponent spelling, and drops `-0.0`; the port
  needs `format_double` to rewrite its shortest digits into CPython `repr`
  rules (`e < -4 || e >= 16`, two-digit signed exponent, `1.0` not `1`,
  `-0.0`). This is the main source of extra code; Goose instead calls a small
  C++ `std::to_chars` helper in `table_io.cpp`.
- **Validation and ownership cost lines and memory.** The spec model grew to
  ~448 code lines, including cross-namespace name checks, cycle detection and
  defensive copies; the deep copy also adds fixture-construction time and
  memory (66 MB on the 100k benchmark; an earlier build without the defensive
  copy measured ~41 MB).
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
  `snprintf("%.17g")`, which is exact for this fixture (quarter-step weights)
  and is marked fixture-specific in the harness. Goose's own test suite was
  therefore not timed.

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
and the spec validation cost most of the port's LOC; a bigger trial should
either target a component where output formatting is not CPython-specific, or
budget for a shared parity layer. Keep Python as the reference oracle and
compare against Goose on every fixture. On this evidence, MoonBit is credible
for a focused native component, but not yet a reason to move all of PyPoE off
Python.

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
../../../.venv/bin/python ../bench_goose.py generate 100000 6 /tmp/goose_big
./goose_bench /tmp/goose_big/data.dat /tmp/goose_big/header.json \
  /tmp/goose_big/virtual_header.json 6 Rows100000.dat >/dev/null

# Goose test-loop substitute: generate 8 x 513-row variants once, then time
# only the eight harness processes (output discarded).
for v in 0 1 2 3 4 5 6 7; do
  ../../../.venv/bin/python ../bench_goose.py generate 513 "$v" "/tmp/goose_v$v" >/dev/null
done
time (for v in 0 1 2 3 4 5 6 7; do
  ./goose_bench "/tmp/goose_v$v/data.dat" "/tmp/goose_v$v/header.json" \
    "/tmp/goose_v$v/virtual_header.json" "$v" Rows513.dat >/dev/null
done)
```
