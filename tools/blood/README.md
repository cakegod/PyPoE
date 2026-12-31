# Blood tooling

Run these from the repository root.

| Tool | What it does |
|---|---|
| `tools/blood/setup-toolchain.sh` | Unpacks pinned Blood 0.0.28, Clang/lld 18, FFI headers/libs and builds `libpypoe_codec.a`; writes `tools/blood/blood` and `tools/blood/clang`. |
| `tools/blood/check.sh` | Runs `blood check`, `blood test`, `blood lint` and `blood build --release` in `blood/`. Pass a subcommand to run only that step. |
| `tools/blood/parity.py` | Compares Blood and Python on `table export`/`table find` bytes, exit codes and errors. |
| `tools/blood/compare-goose.py` | Compares Python, Blood and the built Goose CLI on the same fixture; writes `docs/blood-goose-parity.md`. |
| `tools/blood/mapping.py` | Maps every Goose `*.test.goose` suite to its Blood `*_tests.blood` file; `--check` fails on missing suites. |
| `tools/goose-toolchain/setup-toolchain.sh` | Unpacks the prebuilt Goose v2026.6 compiler, Ubuntu dev headers and pyooz sources for direct Goose builds and tests. |
| `docs/blood-goose-matrix.md` | Full 148-suite Goose test matrix for the built Goose binary (133 passed, 7 failed, 8 compile/link failed) with setup commands and failure classification. |

## Relocatable FFI setup

- `tools/blood/blood` and `tools/blood/clang` resolve the repository root from
  their own path, so moving the workspace does not require editing them.
- `blood/ffi/lib/pypoe_parquet.so` uses an `$ORIGIN`-relative RPATH for the
  unpacked Arrow libraries. The table FFI finds the plugin through
  `PYPOE_PARQUET_PLUGIN` (set by `tools/blood/blood`) or the relative paths
  `ffi/lib/pypoe_parquet.so`, `blood/ffi/lib/pypoe_parquet.so`, and
  `pypoe_parquet.so`; no absolute workspace path is compiled into the archive.
- `tools/blood/setup-toolchain.sh` rebuilds `blood/ffi/lib/libpypoe_codec.a`,
  `libpypoe_tables.a`, and `pypoe_parquet.so` from source when missing or stale.
  The generated libraries and `blood/pypoe_blood` are build outputs; rerun the
  setup script after moving the workspace or changing the FFI sources.

Typical loop:

```sh
tools/blood/setup-toolchain.sh
tools/goose-toolchain/setup-toolchain.sh
(cd blood && ../tools/blood/blood build --release -o ../.cache/pypoe-blood)
python3 tools/blood/parity.py
python3 tools/blood/compare-goose.py --write docs/blood-goose-parity.md
python3 tools/blood/mapping.py --check
```
