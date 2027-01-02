# Blood port report

Branch: `refactor/blood`.
Blood toolchain: `0.0.30 (#b47e811c)`, Clang `18.1.3 (1ubuntu1)` and lld 18,
unpacked without root under `.cache/blood-toolchain/` by
`tools/blood/setup-toolchain.sh`. `tools/blood/build-ffi.sh` builds the FFI
archives/plugin from source after that setup.

The repository now contains only the native Blood implementation. The former
reference implementation tree and the Python implementation are gone; stored
golden CLI outputs under `blood/data/tests/golden/` are the parity oracle.

## Verification block

| Command | Result |
|---|---|
| `cd blood && ../tools/blood/blood check --all-errors` | `ok: check` |
| `cd blood && ../tools/blood/blood lint --format=compact` | exits 0; 0 lint findings |
| `cd blood && ../tools/blood/blood test` | all tests pass |
| `cd blood && ../tools/blood/blood build --release` | ok; produces `blood/pypoe_blood` |
| `tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood` | all golden cases pass |
| `tools/blood/ci.sh all` | check, test, lint, release build and golden verify |

## Golden oracle

- `blood/data/tests/golden/fixture/` stores outputs for the synthetic fixture
  suite: every CLI route, help, completions, config flows, exports and errors.
- `blood/data/tests/golden/real/` stores outputs for the real-data routes:
  table export/catalog, item/mod/passive/gem discovery and exports, batch
  export including `pages.stream`, and related catalog files.
- `tools/blood/toolkit/golden.blood` captures and verifies stdout, stderr, exit
  codes and watched output files. Reports compare with timing keys ignored.

## Removed in round 14

- Modules: `blood/browser`, `blood/patch_report`, `blood/maintainer` and their
  tests.
- Cold features: release packaging, `schema generate`, and the TUI route.
  Module wiki tools remain because `module export` and `batch export` call
  their live routes.
- Reference implementation: the reference tree, reference-only tools, documents and CI steps.
- Build output: `.cache/blood-toolchain/ffi/sysroot/` now carries all FFI
  headers and libraries; no reference sysroot is needed.
