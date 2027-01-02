# Blood tooling

Run these from the repository root.

| Tool | What it does |
|---|---|
| `tools/blood/setup-toolchain.sh` | Unpacks pinned Blood 0.0.30, Clang/lld 18, FFI headers/libs, Kraken codec sources and Arrow/Parquet SDKs; calls `build-ffi.sh`; writes `tools/blood/blood` and `tools/blood/clang`. |
| `tools/blood/build-ffi.sh` | Builds `blood/ffi/lib/libpypoe_codec.a`, `libpypoe_tables.a`, `pypoe_parquet.so` and its private `arrow/` runtime from source; rebuilds stale outputs (`--force` rebuilds all) and compile-checks `dds_codec.c`/`texture_codec.c`. |
| `tools/blood/count-tokens` | Counts production and test tokens over tracked `blood/**/*.blood` files with the real Blood lexer in `toolkit/count_tokens.blood`. |
| `tools/blood/schema-gen` | Regenerates `blood/data/headers.bin` and `table-index.tsv` offsets from `schema.tsv`, `table-index.tsv`, and `field-rules.tsv` (Perl, no Python). |
| `tools/blood/schema-check` | Verifies the generated header arena and table index against all 2,511 layouts; fails loudly on any mismatch or tampering. |
| `tools/blood/check.sh` | Runs `blood check`, `blood test`, `blood lint` and `blood build --release` in `blood/`. Pass a subcommand to run only that step. |
| `tools/blood/ci.sh` | Blood CI gate: `check`, `test`, `lint`, `build`, `golden` or `all`. |
| `tools/blood/toolkit/` | Shared Blood tools package (`blood_tools`): golden output verifier, minimal fixture builder and helper modules. Canonical commands run package entries (`blood_tools.golden.main`). |
| `tools/blood/toolkit/golden.blood` | Captures and verifies the stored CLI golden outputs under `blood/data/tests/golden/` (fixture and real-data cases). |

## Measurement and schema verification

Every report round uses the same token measurement:

```sh
tools/blood/count-tokens
tools/blood/schema-check
```

`schema-gen` owns `blood/data/headers.bin` and the `column_offset` column of
`blood/data/table-index.tsv`; edit only the TSV sources, then regenerate.

## Golden oracle

The golden outputs are the parity oracle. Capture or verify all cases with:

```sh
tools/blood/blood run blood_tools.golden.main -- --capture --blood blood/pypoe_blood
tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood
```

Use `--filter fixture/help` or `--filter real/` to select cases. Fixture cases use
a synthetic DAT/bundle fixture built from `blood/data/schema.tsv`; real-data
cases use the checked-in builds under `blood/data/`. Captures store stdout,
stderr, exit code and any watched files under `blood/data/tests/golden/`.

## FFI build and relocatable runtime

`blood/ffi/lib/` and `blood/pypoe_blood` are build outputs and stay untracked.
`tools/blood/setup-toolchain.sh`:

- Installs the pinned Blood `0.0.30` compiler under `.cache/blood-toolchain/` and
  the pinned Clang/lld 18 toolchain.
- Unpacks the FFI development headers and libraries into
  `.cache/blood-toolchain/ffi/sysroot/`, including Brotli, ImageMagick 6, ICU,
  libevent, libcurl, OpenSSL and PCRE2.
- Downloads and verifies the pyooz 0.0.8 Kraken sources under
  `.cache/blood-toolchain/ffi/ooz/` and builds the codec/tables/Parquet FFI from
  source.
- Unpacks the Apache Arrow/Parquet 16.1.0 SDK and runtime under
  `.cache/blood-ffi/arrow/`.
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
(cd blood && ../tools/blood/blood build --release)
tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood
```
