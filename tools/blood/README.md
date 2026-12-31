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

Typical loop:

```sh
tools/blood/setup-toolchain.sh
tools/goose-toolchain/setup-toolchain.sh
(cd blood && ../tools/blood/blood build --release -o ../.cache/pypoe-blood)
python3 tools/blood/parity.py
python3 tools/blood/compare-goose.py --write docs/blood-goose-parity.md
python3 tools/blood/mapping.py --check
```
