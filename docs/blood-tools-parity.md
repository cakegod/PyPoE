# Blood tools, scripts and docs parity

This document inventories every tool/script and documentation file in the repository
and records its disposition for the Blood port. It closes the open scope question in
`docs/blood-port-report.md` section 7 by stating explicitly what is Blood-specific,
what is shared infrastructure inherited from `refactor/goose`, and what remains a gap.

## Summary

- Tools and scripts: **198 files** total: **76 non-vendor** and **122 vendored**.
  - Blood-specific tooling: **13 files** under `tools/blood/`.
  - Shared/inherited non-vendor tooling: **63 files**.
  - Vendored Goose lint tree: **122 files** under `tools/vendor/`.
- Documentation: **35 files** total: **8 Blood-specific docs** and **27 inherited Goose/Python docs/assets**.
- **Rewritten for Blood**: the compiler wrappers, rootless toolchain setup, FFI build, CI/check gate,
  table/CLI parity scripts, Goose-vs-Blood test mapping, and all `docs/blood-*` evidence/report files.
- **Shared as-is**: Goose compiler/test/analyzer wrappers, authoritative Goose/Python source and fixtures,
  Python release/wiki/benchmark/analysis helpers, Goose CI scripts, vendored lint tree, and the inherited
  Goose/Python guides and plans. These are tooling used to build, test or compare the oracle; they are not
  part of the Blood package and do not need a Blood-language rewrite to remain useful.
- **Added in this pass**: `tools/blood/ci.sh` (Blood CI gate mirroring Goose CI entry points).

## Blood-specific tools (`tools/blood/`)

| File | Role |
|---|---|
| `tools/blood/README.md` | Documentation for the Blood toolchain and verification tools. |
| `tools/blood/blood` | Pinned Blood 0.0.28 compiler wrapper; resolves repo root from its own path. |
| `tools/blood/build-ffi.sh` | Rebuilds libpypoe_codec.a, libpypoe_tables.a and relocatable pypoe_parquet.so from source. |
| `tools/blood/check.sh` | Runs Blood check, test, lint and release build; optional subcommand. |
| `tools/blood/ci.sh` | Blood CI gate (check/test/lint/build/mapping/parity/all); added to mirror Goose CI entry points. |
| `tools/blood/clang` | Pinned Clang/lld 18 wrapper with private sysroot and FFI paths. |
| `tools/blood/compare-goose.py` | Python/Blood/Goose fixture output comparison; writes docs/blood-goose-parity.md. |
| `tools/blood/differential.py` | 41-case Blood/Goose/Python synthetic differential runner; writes docs/blood-differential.md (39/41 Blood=Goose). |
| `tools/blood/differential_real.py` | 17-case real-game-data differential runner on PoE 1 ItemClasses.datc64; writes docs/blood-real-differential.md (17/17 Blood=Goose). |
| `tools/blood/mapping.py` | Maps all 148 Goose test suites to Blood test files; --check fails on missing suites. |
| `tools/blood/parity.py` | Blood vs Python vs Goose table export/find parity cases. |
| `tools/blood/setup-toolchain.sh` | Rootless setup of Blood, Clang/lld, ImageMagick/pyooz/Arrow and FFI libraries; regenerates wrappers. |

## Shared Goose oracle, analysis and CI tooling

| File | Disposition | Rationale |
|---|---|---|
| `tools/__init__.py` | Shared Python helper | Typed process runner/package marker shared by repository Python tools. |
| `tools/analysis/README.md` | Shared Goose analysis | Analyzes Goose source trees and tests; Goose-language developer tool retained as-is. |
| `tools/analysis/analysis.test.goose` | Shared Goose analysis | Analyzes Goose source trees and tests; Goose-language developer tool retained as-is. |
| `tools/analysis/core/scan.goose` | Shared Goose analysis | Analyzes Goose source trees and tests; Goose-language developer tool retained as-is. |
| `tools/analysis/main.goose` | Shared Goose analysis | Analyzes Goose source trees and tests; Goose-language developer tool retained as-is. |
| `tools/ci/__init__.py` | Shared Goose/Python CI | Python package marker for shared CI helpers. |
| `tools/ci/audit.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-codec.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-discovery.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-download.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-fixtures.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-game.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-inventory.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-knowledge.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-link-fallback-test.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-maintainer-batch-bench.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-maintainer-eval.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-maintainer-gate.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-maintainer-prose-eval.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-maintainer-regression.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-maintainer-task-eval.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-maintainer.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-package.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-parity.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-parquet.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-patch.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-schema.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-tables.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-tests.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-wiki-review.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose-wiki.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/goose.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/mutate.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/quality.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/reports.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/rules.py.txt` | Shared Goose/Python CI | Fixture for security/lint rule tests; shared test data. |
| `tools/ci/runtime.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/security.sh` | Shared Goose/Python CI | Goose/Python repository CI script; runs Goose/Python tooling, not rewritten; Blood CI gate is tools/blood/ci.sh. |
| `tools/ci/smoke_install.py` | Shared Goose/Python CI | Python installed-distribution smoke test; shared Python release tool. |
| `tools/client_tooltips.py` | Shared Python wiki/gem tooling | Offline wiki audit/replay or gem tooltip parity helper for the Python/Goose workflow; not Blood runtime. |
| `tools/gem_parity.py` | Shared Python wiki/gem tooling | Offline wiki audit/replay or gem tooltip parity helper for the Python/Goose workflow; not Blood runtime. |
| `tools/goose` | Shared Goose oracle/toolchain | Goose compiler wrapper; used to build the Goose comparison CLI and run goose-test. |
| `tools/goose-analyze` | Shared Goose oracle/toolchain | Goose source metrics/analysis wrapper; Goose-language tool, no Blood rewrite needed. |
| `tools/goose-test` | Shared Goose oracle/toolchain | Goose test harness wrapper; runs Goose suites for matrix/comparison. |
| `tools/goose-toolchain/cc` | Shared Goose oracle/toolchain | Rootless prebuilt Goose compiler, C wrapper, setup script and Ooz sources for direct Goose comparison; not Blood runtime. |
| `tools/goose-toolchain/goose` | Shared Goose oracle/toolchain | Rootless prebuilt Goose compiler, C wrapper, setup script and Ooz sources for direct Goose comparison; not Blood runtime. |
| `tools/goose-toolchain/setup-toolchain.sh` | Shared Goose oracle/toolchain | Rootless prebuilt Goose compiler, C wrapper, setup script and Ooz sources for direct Goose comparison; not Blood runtime. |
| `tools/goose_benchmark.py` | Shared Python benchmark tooling | Warm-cache CLI or offline runtime benchmark; usable to compare future Blood binaries but not rewritten. |
| `tools/process.py` | Shared Python helper | Typed process runner/package marker shared by repository Python tools. |
| `tools/redesign/__init__.py` | Shared Python redesign/benchmark | Baseline, DAT benchmark or source-inventory tool for the Python/Goose redesign record; not Blood runtime. |
| `tools/redesign/baseline.py` | Shared Python redesign/benchmark | Baseline, DAT benchmark or source-inventory tool for the Python/Goose redesign record; not Blood runtime. |
| `tools/redesign/bench_dat.py` | Shared Python redesign/benchmark | Baseline, DAT benchmark or source-inventory tool for the Python/Goose redesign record; not Blood runtime. |
| `tools/redesign/inventory.py` | Shared Python redesign/benchmark | Baseline, DAT benchmark or source-inventory tool for the Python/Goose redesign record; not Blood runtime. |
| `tools/release/__init__.py` | Shared Python release tooling | Snapshot, hash, probe or catalogue scan used for Python/Goose wiki release workflow; not Blood runtime. |
| `tools/release/fetch_unique_snapshot.py` | Shared Python release tooling | Snapshot, hash, probe or catalogue scan used for Python/Goose wiki release workflow; not Blood runtime. |
| `tools/release/poe1_hash.py` | Shared Python release tooling | Snapshot, hash, probe or catalogue scan used for Python/Goose wiki release workflow; not Blood runtime. |
| `tools/release/probe_unique_data.py` | Shared Python release tooling | Snapshot, hash, probe or catalogue scan used for Python/Goose wiki release workflow; not Blood runtime. |
| `tools/release/scan_unique_catalogue.py` | Shared Python release tooling | Snapshot, hash, probe or catalogue scan used for Python/Goose wiki release workflow; not Blood runtime. |
| `tools/runtime_benchmark.py` | Shared Python benchmark tooling | Warm-cache CLI or offline runtime benchmark; usable to compare future Blood binaries but not rewritten. |
| `tools/wiki_archive.py` | Shared Python wiki/gem tooling | Offline wiki audit/replay or gem tooltip parity helper for the Python/Goose workflow; not Blood runtime. |
| `tools/wiki_dependencies.py` | Shared Python wiki/gem tooling | Offline wiki audit/replay or gem tooltip parity helper for the Python/Goose workflow; not Blood runtime. |
| `tools/wiki_gem_review.py` | Shared Python wiki/gem tooling | Offline wiki audit/replay or gem tooltip parity helper for the Python/Goose workflow; not Blood runtime. |
| `tools/wiki_refresh.py` | Shared Python wiki/gem tooling | Offline wiki audit/replay or gem tooltip parity helper for the Python/Goose workflow; not Blood runtime. |
| `tools/vendor/**` (122 files) | Shared Goose lint vendor tree | Vendored third-party lint rules and dependencies used by Goose tooling; retained unchanged, not part of Blood runtime. |

## Documentation

| File | Disposition | Notes |
|---|---|---|
| `docs/blood-cli-parity.md` | Blood-specific (new) | CLI parity evidence and known differences; Blood-specific. |
| `docs/blood-differential.md` | Blood-specific (new) | Generated 41-case Blood vs Goose vs Python differential evidence (39/41 Blood=Goose). |
| `docs/blood-goose-matrix.md` | Blood-specific (new) | Goose self-matrix (Goose suites against Goose), not Blood differential parity. |
| `docs/blood-goose-parity.md` | Blood-specific (new) | Generated Python/Blood/Goose table parity evidence. |
| `docs/blood-port-report.md` | Blood-specific (new) | Main Blood port report and verification block. |
| `docs/blood-real-differential.md` | Blood-specific (new) | Generated 17-case real game-data differential evidence on PoE 1 ItemClasses.datc64. |
| `docs/blood-test-mapping.md` | Blood-specific (new) | Generated 148-row Goose-suite to Blood-test mapping. |
| `docs/blood-tools-parity.md` | Blood-specific (new) | This inventory. |
| `docs/guides/export.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/gem-parity.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-agent.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-cargo-query-plan.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-context.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-corpus.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-graph-derivations.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-lineage.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-prose.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-retrieval.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-source-review.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-table-review.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer-task.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/maintainer.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/poe2-skill-rendering.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/poe2-uniques-1.0.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/release.md` | Shared inherited doc | Inherited Goose/Python user or maintainer guide; describes the shared CLI/workflow and was not rewritten for Blood internals. |
| `docs/guides/tui-comparison.png` | Shared inherited doc | Inherited Goose/Python guide image asset; retained as shared documentation. |
| `docs/guides/tui-home.png` | Shared inherited doc | Inherited Goose/Python guide image asset; retained as shared documentation. |
| `docs/plans/data-integrity.md` | Shared inherited doc | Inherited Goose/Python planning or audit record; historical design evidence, not a Blood runtime component. |
| `docs/plans/goose-tests.md` | Shared inherited doc | Inherited Goose/Python planning or audit record; historical design evidence, not a Blood runtime component. |
| `docs/plans/goose.md` | Shared inherited doc | Inherited Goose/Python planning or audit record; historical design evidence, not a Blood runtime component. |
| `docs/plans/poe2wiki-recovery-2026-12-16.md` | Shared inherited doc | Inherited Goose/Python planning or audit record; historical design evidence, not a Blood runtime component. |
| `docs/plans/poe2wiki-table-pilot.md` | Shared inherited doc | Inherited Goose/Python planning or audit record; historical design evidence, not a Blood runtime component. |
| `docs/plans/poe2wiki-warning-audit-2026-12-17.md` | Shared inherited doc | Inherited Goose/Python planning or audit record; historical design evidence, not a Blood runtime component. |
| `docs/plans/redesign.md` | Shared inherited doc | Inherited Goose/Python planning or audit record; historical design evidence, not a Blood runtime component. |
| `docs/plans/wiki-data-audit.md` | Shared inherited doc | Inherited Goose/Python planning or audit record; historical design evidence, not a Blood runtime component. |

## What is genuinely left

- The inherited Goose CI scripts (`tools/ci/*.sh`) still invoke the Goose/Python toolchain rather than the
  Blood CLI. Blood has its own gate (`tools/blood/check.sh`, `tools/blood/ci.sh`) and parity/mapping tools;
  no Goose CI script was rewritten to dispatch Blood because they validate the Goose oracle.
- There is no Blood-language reimplementation of `goose-analyze`, the benchmark scripts, or the Python
  wiki/release/redesign helpers. They are shared developer tools; rewriting them is unnecessary unless the
  scope explicitly requires every repository script to be written in Blood.
- The inherited 27 Goose/Python docs and image assets were not rewritten with Blood-specific text; all Blood
  status, design departures and evidence live in `docs/blood-*.md`.
- `tools/vendor/` remains the Goose vendored lint tree; Blood relies on the pinned Blood compiler/linter
  (`blood check`, `blood test`, `blood lint`) rather than porting those rules.

Verification of the added wrapper: `bash -n tools/blood/ci.sh`, `tools/blood/ci.sh check`,
`tools/blood/ci.sh mapping`, and `tools/blood/ci.sh parity` were run from the repository root.
