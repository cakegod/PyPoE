# Blood tooling

Run these from the repository root.

| Tool | What it does |
|---|---|
| `tools/blood/setup-toolchain.sh` | Unpacks pinned Blood 0.0.28, Clang/lld 18, FFI headers/libs, pyooz and Arrow/Parquet SDKs; calls `build-ffi.sh`; writes `tools/blood/blood` and `tools/blood/clang`. |
| `tools/blood/build-ffi.sh` | Builds `blood/ffi/lib/libpypoe_codec.a`, `libpypoe_tables.a`, `pypoe_parquet.so` and its private `arrow/` runtime from source; rebuilds stale outputs (`--force` rebuilds all) and compile-checks `dds_codec.c`/`texture_codec.c`. |
| `tools/blood/check.sh` | Runs `blood check`, `blood test`, `blood lint` and `blood build --release` in `blood/`. Pass a subcommand to run only that step. |
| `tools/blood/ci.sh` | Blood CI gate: `check`, `test`, `lint`, `build`, `mapping`, `parity` or `all` (mirrors the Goose CI entry points). |
| `tools/blood/parity.py` | Compares Blood, Python and Goose on `table export`/`table find` bytes, exit codes and errors. |
| `tools/blood/compare-goose.py` | Compares Python, Blood and the built Goose CLI on the same fixture; writes `docs/blood-goose-parity.md`. |
| `tools/blood/mapping.py` | Maps every Goose `*.test.goose` suite to its Blood `*_tests.blood` file; `--check` fails on missing suites. |
| `tools/goose-toolchain/setup-toolchain.sh` | Unpacks the prebuilt Goose v2026.6 compiler, Ubuntu dev headers and pyooz sources for direct Goose builds and tests. |
| `docs/blood-goose-matrix.md` | Full 148-suite Goose test matrix for the built Goose binary (133 passed, 7 failed, 8 compile/link failed) with setup commands and failure classification. |
| `docs/blood-tools-parity.md` | Inventory of every Goose tool, script and doc with its Blood disposition (shared, replaced or remaining gap). |

## FFI build and relocatable runtime

`blood/ffi/lib/` and `blood/pypoe_blood` are generated build outputs and are
ignored by git. A fresh checkout needs one toolchain setup before a Blood build:

```sh
tools/blood/setup-toolchain.sh
(cd blood && ../tools/blood/blood check && ../tools/blood/blood test)
```

What `setup-toolchain.sh` does:

- Downloads/unpacks Blood 0.0.28, Clang/lld 18 and Brotli/ImageMagick 6 headers
  and runtime under `.cache/blood-toolchain/`.
- Downloads/unpacks pyooz 0.0.8 Kraken/LZNA/BitKnit sources and the Apache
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
python3 tools/blood/parity.py
python3 tools/blood/compare-goose.py --write docs/blood-goose-parity.md
python3 tools/blood/mapping.py --check
```
