# Contributing

This branch keeps only the native Blood port and the native Goose reference
implementation. There are no interpreted-language sources, packages or test
harnesses in the tree.

## Requirements

- Linux x86-64 with Git, a C/C++ toolchain, Clang/lld 18 and the FFI
  development libraries listed in the README.
- The pinned Blood `0.0.30` toolchain, installed by
  `tools/blood/setup-toolchain.sh`.
- For Goose comparisons, the native Goose v2026.6 toolchain installed by
  `make setup`.

## Build and check

```sh
tools/blood/setup-toolchain.sh
cd blood
../tools/blood/blood check --all-errors
../tools/blood/blood lint --format=compact
../tools/blood/blood test
../tools/blood/blood build --release
```

Or run the same steps from the repository root with
`tools/blood/ci.sh [check|lint|test|build|parity|mapping|all]`.

Lint must report zero findings. Do not widen `blood/blood-lint.json` or add
suppressions; fix the code.

## Parity tools

The parity and benchmark tools are native Blood programs under `tools/blood/`:

```sh
tools/blood/blood run tools/blood/mapping.blood -- --check
tools/blood/blood run tools/blood/parity.blood
tools/blood/blood run tools/blood/compare-goose.blood -- --write docs/blood-goose-parity.md
tools/blood/blood run tools/blood/differential.blood -- --write docs/blood-differential.md
tools/blood/blood run tools/blood/differential_real.blood -- --write docs/blood-real-differential.md
tools/blood/blood run tools/blood/benchmark.blood -- --verify-only
```

`mapping.blood -- --check` verifies all 148 Goose test suites map to Blood
tests. `parity.blood` compares Blood with Goose on table exports, finds and
`--help`. `differential.blood` records 41 synthetic-fixture cases: 39 match
Goose byte-for-byte and 2 expose known Goose CLI parser bugs.
`differential_real.blood` runs the 17 real-data cases and matches Goose on all
17. `benchmark.blood` verifies every timed case has equal output before timing.

For the full release benchmark with cold-cache systems timings:

```sh
tools/blood/blood run tools/blood/benchmark.blood -- --measure-systems --write docs/blood-vs-goose-benchmark.md
```

This also refreshes section 10 of `docs/blood-port-report.md`. For bounded
Goose test-suite timings:

```sh
tools/blood/blood run tools/blood/goose-suite-times.blood -- --timeout 20 --jobs 4
```

## Documentation

Update the generated evidence documents with the commands above, and keep the
exact toolchain version name `0.0.30` in docs, the package manifest and the
setup script. `docs/real-game-data-needed.txt` lists the remaining real-data
coverage gap.

## Credits

[OmegaK2](https://github.com/OmegaK2/PyPoE) created PyPoE.
[brather1ng](https://github.com/brather1ng/RePoE) and the community wiki
maintained subsequent forks.
