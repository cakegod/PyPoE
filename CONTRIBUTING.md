# Contributing

This branch contains only the native Blood implementation. There are no
interpreted-language sources, packages or test harnesses in the tree.

## Requirements

- Linux x86-64 with Git, a C/C++ toolchain, Clang/lld 18 and the FFI
  development libraries listed in the README.
- The pinned Blood `0.0.30` toolchain, installed by
  `tools/blood/setup-toolchain.sh`.

## Build and check

```sh
tools/blood/setup-toolchain.sh
cd blood
../tools/blood/blood check --all-errors
../tools/blood/blood lint --format=compact
../tools/blood/blood test
../tools/blood/blood build --release
cd ..
tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood
```

Or run the same steps from the repository root with
`tools/blood/ci.sh [check|lint|test|build|golden|all]`.

Lint must report zero findings. Do not widen `blood/blood-lint.json` or add
suppressions; fix the code.

## Golden oracle

The golden outputs under `blood/data/tests/golden/` are the parity oracle.
Capture regenerates the watched stdout, stderr, exit code and files; verify
compares against the stored outputs:

```sh
tools/blood/blood run blood_tools.golden.main -- --capture --blood blood/pypoe_blood
tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood
tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood --filter fixture/
```

Commit changed golden outputs only for intended CLI behavior changes.

## Documentation

Keep documentation minimal and direct. Keep the exact toolchain version name
`0.0.30` in docs, the package manifest and the setup script.
`docs/real-game-data-needed.txt` lists the remaining real-data coverage gap.

## Credits

[OmegaK2](https://github.com/OmegaK2/PyPoE) created PyPoE.
[brather1ng](https://github.com/brather1ng/RePoE) and the community wiki
maintained subsequent forks.
