# Blood tools, scripts and docs parity

This document inventories the Blood port tooling and the shared Goose tooling it
uses. It closes the open scope question in `docs/blood-port-report.md` sections 8 and 9.

## Summary

- Blood-specific verification tools live in the Blood package `tools/blood/toolkit/`
  and run with `tools/blood/blood run blood_tools.<tool>.main -- <args>`. The
  `tools/blood/*.blood` files at the old paths are Blood compatibility shims.
  Case tables live in `benchmark_cases.json` and `differential_cases.json`;
  shared helpers are split between `common_io.blood` and `common_format.blood`.
- The branch has no tracked files from the retired script runtime. All checks,
  tests, differential runners, mapping and benchmark tools are Blood scripts.
- **Shared as-is**: the Goose compiler/test/analyzer wrappers, authoritative Goose
  source and fixtures, inherited Goose CI shell scripts, vendored lint tree, and the
  inherited Goose guides and plans. These build, test or compare the Goose oracle.
- **Rewritten for Blood**: toolchain setup, compiler wrappers, FFI build, CI/check
  gate, parity tools, differential tools, Goose-suite mapping, benchmark runner,
  suite timing runner and all `docs/blood-*` evidence/report files.
- **Toolchain:** pinned Blood `0.0.30`; wrapper `tools/blood/blood` and manifest
  `blood/package.blood` use the exact version name `0.0.30`.

## Blood-specific tools (`tools/blood/`)

| File | Role |
|---|---|
| `tools/blood/README.md` | Documentation for the Blood toolchain and verification tools. |
| `tools/blood/blood` | Pinned Blood 0.0.30 compiler wrapper; resolves repo root from its own path. |
| `tools/blood/clang` | Pinned Clang/lld 18 wrapper with private sysroot and FFI paths. |
| `tools/blood/setup-toolchain.sh` | Rootless setup of Blood 0.0.30, Clang/lld, ImageMagick/Kraken/Arrow and FFI libraries; regenerates wrappers. |
| `tools/blood/build-ffi.sh` | Rebuilds `libpypoe_codec.a`, `libpypoe_tables.a` and relocatable `pypoe_parquet.so` from source. |
| `tools/blood/check.sh` | Runs Blood check, test, lint and release build; optional subcommand. |
| `tools/blood/ci.sh` | Blood CI gate: `check`, `test`, `lint`, `build`, `mapping`, `parity`, `differential` or `all`; `differential` runs the synthetic and real differentials (the normal `all` gate includes both). |
| `tools/blood/mapping.blood` | Maps all 148 Goose test suites to Blood test files; `-- --check` fails on missing suites. |
| `tools/blood/parity.blood` | Blood vs Goose table export/find parity cases and diagnostics; `RESULT PASS`. |
| `tools/blood/compare-goose.blood` | Blood vs Goose fixture output comparison; writes `docs/blood-goose-parity.md`. |
| `tools/blood/differential.blood` | 41-case Blood vs Goose synthetic differential runner; builds DAT fixtures from `blood/data/schema.tsv` into `.cache/blood-differential/`, writes `docs/blood-differential.md` (39/41 Blood=Goose, 2 Goose parser bugs); `-- --build-benchmark-fixtures DIR` builds the benchmark fixture tree. |
| `tools/blood/differential_real.blood` | 33-case real-game-data differential runner (17 repository fixture cases plus 16 live-build PoE 1/PoE 2 cases, including full 1,385-draft gem export and full PoE 2 passive artwork); writes `docs/blood-real-differential.md` (33/33 Blood=Goose). |
| `tools/blood/benchmark.blood` | Blood vs Goose release benchmark with equal-output checks, per-case wall/RSS measurement, systems timings and Markdown output; builds its fixture via `differential.blood -- --build-benchmark-fixtures .cache/benchmark/fixture` and writes `docs/blood-vs-goose-benchmark.md`. |
| `tools/blood/goose-suite-times.blood` | Runs all 148 Goose test suites with a per-suite timeout and records bounded per-suite and wall times; `-- --write PATH` writes the Markdown table, and `-- --from-json PATH --write PATH` re-renders it from an existing JSON run. |
| `tools/blood/toolkit/` | Shared Blood package for all seven tools (`common_io.blood`, `common_format.blood`, `fixture.blood`, JSON case tables, per-tool modules, split benchmark modules); declared in root `workspace.blood`. Canonical commands run package entries; `tools/blood/*.blood` are compatibility shims. |

## Shared Goose oracle, analysis and CI tooling

| Area | Disposition | Rationale |
|---|---|---|
| `goose/` source, data and fixtures | Shared Goose oracle | Authoritative Goose implementation and test corpus used for comparison. |
| `tools/goose`, `tools/goose-test`, `tools/goose-toolchain/` | Shared Goose toolchain | Builds the Goose comparison binary and runs Goose suites. |
| `tools/analysis/` | Shared Goose analysis | Goose-language source and test analysis tool; retained as-is. |
| `tools/ci/*.sh` | Shared Goose CI | Inherited Goose repository CI scripts for the Goose oracle; Blood CI gate is `tools/blood/ci.sh`. |
| `tools/vendor/` | Shared Goose lint tree | Vendored third-party lint rules used by Goose tooling; retained unchanged. |
| `goose/data/commands.tsv`, `goose/data/schema.tsv` | Shared fixture data | Authoritative Goose catalog/schema data copied where needed into `blood/data/`. |

## Documentation

| File | Disposition | Notes |
|---|---|---|
| `docs/blood-cli-parity.md` | Blood-specific | CLI parity evidence and known differences. |
| `docs/blood-differential.md` | Blood-specific | Generated 41-case Blood vs Goose differential evidence (39/41 Blood=Goose). |
| `docs/blood-goose-matrix.md` | Blood-specific | Goose self-matrix (Goose suites against Goose), not Blood differential parity. |
| `docs/blood-goose-parity.md` | Blood-specific | Generated Blood vs Goose table parity evidence. |
| `docs/blood-port-report.md` | Blood-specific | Main Blood port report and verification block. |
| `docs/blood-real-differential.md` | Blood-specific | Generated 33-case real game-data differential evidence (17 repository fixture cases plus 16 live-build PoE 1/PoE 2 cases). |
| `docs/blood-test-mapping.md` | Blood-specific | Generated 148-row Goose-suite to Blood-test mapping. |
| `docs/blood-tools-parity.md` | Blood-specific | This inventory. |
| `docs/guides/*` | Shared inherited docs | Inherited Goose user and maintainer guides and image assets; not rewritten for Blood internals. |
| `docs/plans/*` | Shared inherited docs | Inherited Goose planning and audit records; historical design evidence. |

## What is genuinely left

- The inherited Goose CI shell scripts validate the Goose oracle; they are not part
  of the Blood gate.
- Shared Goose analysis and vendored lint trees remain Goose-language tooling.
- The inherited Goose docs and image assets were not rewritten with Blood-specific
  text; all Blood status, design departures and evidence live in `docs/blood-*.md`.
- `tools/vendor/` remains the Goose vendored lint tree; Blood relies on the pinned
  Blood compiler/linter (`blood check`, `blood test`, `blood lint`).

Verification of the Blood tooling: `bash -n tools/blood/ci.sh`,
`tools/blood/ci.sh check`, `tools/blood/ci.sh mapping`, and
`tools/blood/ci.sh parity` run from the repository root.
