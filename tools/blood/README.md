# Blood tooling

Run these from the repository root.

| Tool | What it does |
|---|---|
| `tools/blood/setup-toolchain.sh` | Unpacks pinned Blood 0.0.30, Clang/lld 18, FFI headers/libs, Kraken codec sources and Arrow/Parquet SDKs; calls `build-ffi.sh`; writes `tools/blood/blood` and `tools/blood/clang`. |
| `tools/blood/build-ffi.sh` | Builds `blood/ffi/lib/libpypoe_codec.a`, `libpypoe_tables.a`, `pypoe_parquet.so` and its private `arrow/` runtime from source; rebuilds stale outputs (`--force` rebuilds all) and compile-checks `dds_codec.c`/`texture_codec.c`. |
| `tools/blood/check.sh` | Runs `blood check`, `blood test`, `blood lint` and `blood build --release` in `blood/`. Pass a subcommand to run only that step. |
| `tools/blood/ci.sh` | Blood CI gate: `check`, `test`, `lint`, `build`, `mapping`, `parity`, `differential` or `all` (mirrors the Goose CI entry points). |
| `tools/blood/toolkit/` | Shared Blood tools package (`blood_tools`): shared helpers, schema fixture builder, case data JSON files, per-tool modules and split benchmark modules. Canonical commands run package entries (`blood_tools.<tool>.main`); `tools/blood/*.blood` are compatibility shims for those entries. |
| `tools/blood/parity.blood` | Compares Blood and Goose on `table export`/`table find` bytes, exit codes and errors. |
| `tools/blood/compare-goose.blood` | Compares Blood and the built Goose CLI on the same fixture; writes `docs/blood-goose-parity.md`. |
| `tools/blood/differential.blood` | Builds synthetic DAT fixtures from `blood/data/schema.tsv` and runs 41 Blood/Goose CLI differential cases; writes `docs/blood-differential.md` (39/41 Blood=Goose, 2 Goose parser bugs). `-- --build-benchmark-fixtures DIR` builds the benchmark fixture tree. |
| `tools/blood/differential_real.blood` | Runs 33 real-data differential cases (17 repository fixture cases plus 16 live-build PoE 1/PoE 2 cases); writes `docs/blood-real-differential.md` (33/33 Blood=Goose). |
| `tools/blood/benchmark.blood` | Head-to-head Blood vs Goose release benchmark with equal-output checks, wall/RSS measurement, systems timings and Markdown output; writes `docs/blood-vs-goose-benchmark.md`. | 
| `tools/blood/goose-suite-times.blood` | Runs all 148 Goose test suites with a per-suite timeout and records bounded per-suite and wall times; `-- --write PATH` writes Markdown, and `-- --from-json PATH --write PATH` re-renders from an existing JSON run. |
| `tools/blood/mapping.blood` | Maps every Goose `*.test.goose` suite to its Blood `*_tests.blood` file; `--check` fails on missing suites. |
| `tools/goose-toolchain/setup-toolchain.sh` | Unpacks the prebuilt Goose v2026.6 compiler, Ubuntu dev headers and Kraken codec sources for direct Goose builds and tests. |
| `docs/blood-goose-matrix.md` | Full 148-suite Goose test matrix for the built Goose binary (133 passed, 7 failed, 8 compile/link failed) with setup commands and failure classification. |
| `docs/blood-tools-parity.md` | Inventory of every Goose tool, script and doc with its Blood disposition (shared, replaced or remaining gap). |

## Shared Blood tools package

The tool logic lives in `tools/blood/toolkit/`, declared as a member of the root
`workspace.blood` (Blood `0.0.30`). `common_io.blood` holds shared stdio,
filesystem, environment and process helpers; `common_format.blood` holds shared
JSON, hashing, comparison and formatting helpers; `fixture.blood` builds the
schema-driven DAT/bundle/artwork fixtures for differential and benchmark runs.
`benchmark_cases.json` and `differential_cases.json` hold the case tables, and
each tool has its own module with a `pub fn main()` entry. The benchmark is split
into orchestration (`benchmark.blood`), measurement (`benchmark_measure.blood`),
systems measurement (`benchmark_systems.blood`), systems reporting
(`benchmark_system_report.blood`), machine/size stats (`benchmark_stats.blood`),
result persistence (`benchmark_results.blood`) and report rendering
(`benchmark_report.blood`).

Canonical commands run the package entries directly. The `tools/blood/*.blood`
files at the old paths are compatibility shims that forward to the same entries;
both forms work from the repository root:

```sh
tools/blood/blood run blood_tools.benchmark.main -- --verify-only
tools/blood/blood run blood_tools.mapping.main -- --check
cd blood && ../tools/blood/blood check
```

## FFI build and relocatable runtime

`blood/ffi/lib/` and `blood/pypoe_blood` are generated build outputs and are
ignored by git. A fresh checkout needs one toolchain setup before a Blood build:

```sh
tools/blood/setup-toolchain.sh
(cd blood && ../tools/blood/blood check && ../tools/blood/blood test)
```

What `setup-toolchain.sh` does:

- Downloads/unpacks Blood 0.0.30, Clang/lld 18 and Brotli/ImageMagick 6 headers
  and runtime under `.cache/blood-toolchain/`.
- Downloads/unpacks the 0.0.8 Kraken/LZNA/BitKnit codec sources and the Apache
  Arrow/Parquet 16.1.0 SDK and runtime under `.cache/blood-ffi/arrow/`.
- Calls `tools/blood/build-ffi.sh`, which builds the static FFI archives and
  `pypoe_parquet.so` from `blood/ffi/pypoe_codec.cpp` and `blood/ffi/table_io.cpp`.
  The plugin links the unpacked Arrow libraries and copies the needed runtime
  shared libraries into `blood/ffi/lib/arrow/`; its RPATH is `$ORIGIN/arrow`.
  The plugin therefore does not depend on a workspace-absolute path or on
  `LD_LIBRARY_PATH` for the Arrow runtime.
- `dds_codec.c` and `texture_codec.c` are compiled into the Blood binary by
  `blood/package.blood`; `build-ffi.sh` also compile-checks them with the pinned
  Clang.

`tools/blood/blood` and `tools/blood/clang` resolve the repository root from
their own path and set `PYPOE_PARQUET_PLUGIN` to
`blood/ffi/lib/pypoe_parquet.so`. The plugin also accepts an explicit
`PYPOE_PARQUET_PLUGIN` override and falls back to relative `ffi/lib/...` paths.
After moving the workspace or changing `blood/ffi/*.c*` or `table_io.cpp`, rerun
`tools/blood/setup-toolchain.sh` (or `tools/blood/build-ffi.sh --force`). Build
outputs stay untracked in git and can be deleted safely before rebuilding.

Typical loop:

```sh
tools/blood/setup-toolchain.sh
tools/goose-toolchain/setup-toolchain.sh
(cd blood && ../tools/blood/blood build --release -o ../.cache/pypoe-blood)
tools/blood/blood run blood_tools.parity.main
tools/blood/blood run blood_tools.compare_goose.main -- --write docs/blood-goose-parity.md
tools/blood/blood run blood_tools.mapping.main -- --check
tools/blood/blood run blood_tools.differential.main -- --write docs/blood-differential.md
tools/blood/blood run blood_tools.benchmark.main -- --measure-systems --write docs/blood-vs-goose-benchmark.md
tools/blood/blood run blood_tools.goose_suite_times.main -- --timeout 20 --jobs 4 --write docs/goose-suite-times.md
```
