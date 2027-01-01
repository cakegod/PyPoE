# Blood port report

Branch: `refactor/blood`, created from `refactor/goose` at `0b6d8ae7`.
Blood toolchain: `0.0.30 (#b47e811c)`, Clang `18.1.3 (1ubuntu1)` and lld 18,
unpacked without root under `.cache/blood-toolchain/` by
`tools/blood/setup-toolchain.sh`. `tools/blood/build-ffi.sh` builds the FFI
archives/plugin from source after that setup. The 0.0.30 manifest uses
per-target `Ffi.links`; the local `ContextStack` service and internal public
result/state structs are `@sealed`. Impl keys are package-scoped and the
source uses no `pub impl`/`priv impl` modifiers. There are no log tests and no
RSA/P-256/P-384 code paths, so `std.Log.Sim` and the new `crypto.Crypto` ops
are not needed.
Goose comparison toolchain: prebuilt Goose `v2026.6` plus Ubuntu 24.04
development headers and Kraken sources under `.cache/goose-toolchain/`
by `tools/goose-toolchain/setup-toolchain.sh`.

Data files in `blood/data/` are byte-identical copies of the 24 Goose data files.

## Verification block

Run on 2027-01-01 from the shared VM on the final integrated tree:

| Command | Result |
|---|---|
| `cd blood && ../tools/blood/blood check --all-errors` | `ok: check` |
| `cd blood && ../tools/blood/blood test` | **678 picked, 678 passed, 0 failed, 0 skipped, 0 refused** |
| `cd blood && ../tools/blood/blood build --release` | ok; `blood/pypoe_blood` is 3,574,312 bytes |
| `cd blood && ../tools/blood/blood lint --format=compact` | exits **0**; **0 lint findings** (advice and warnings) |
| `tools/blood/ci.sh all` | **exit 0** — check, 678 tests, lint 0, release build, mapping, parity, synthetic 39/41 (two documented Goose parser faults, generated doc unchanged), real 33/33 |
| `tools/blood/blood run blood_tools.mapping.main -- --check` | **148 total, 148 mapped, 0 missing** |
| `tools/blood/blood run blood_tools.compare_goose.main` | **Result: PASS** (9 valid export cases + 2 find cases) |
| `tools/blood/blood run blood_tools.parity.main` | **RESULT PASS** (Blood vs Goose export/find/missing-dir/help cases) |
| `tools/blood/blood run blood_tools.differential.main -- --write docs/blood-differential.md` | **41 cases: Blood = Goose 39, Blood != Goose 2** — both remaining cases are Goose parser bugs; see section 5 |
| `tools/blood/blood run blood_tools.differential_real.main` | **33 real-data cases: Blood = Goose 33/33** (details in `docs/blood-real-differential.md`) |
| Goose self-matrix (`docs/goose-suite-times.md`) | **115 Goose suites passed, 17 failed, 16 timed out** out of 148 under the bounded 20 s per-suite runner with `.cache/arrow-sdk` in `LD_LIBRARY_PATH`. **This tests Goose itself in this VM; it is not a Blood-vs-Goose differential matrix.** |

### Blood 0.0.30 upgrade record

- `tools/blood/setup-toolchain.sh` installs the exact `0.0.30` archive; `tools/blood/blood` reports `blood 0.0.30 (#b47e811c, store vintage #0a10e4f8)`. Both `workspace.blood` and `blood/package.blood` were updated with `BLOOD_TOOLCHAIN=local blood rewrite --to 0.0.30 --from <prior-pin> --apply`; `blood update`, `blood pkg update` and `blood load .` ran as documented. The checkout-pin floor moved to `0.0.30`; the first build uses the new compiler store vintage.
- `api-diff` for 0.0.30 is `0 removed, 0 changed, 0 added`: there are no new or changed `std`/`pkg` APIs and no FFI ABI change. The FFI archives/plugin were rebuilt from source by `setup-toolchain.sh` (`build-ffi.sh`); no FFI migration was needed.
- Stricter ownership checks were applied: two new `view_escapes` rejections in the 4k passive path were fixed with owned clones in `passives/passive_art_paths_4k` and `root/cli_mod_passive`; check passes with no remaining lent rebind violations.
- New lints/checks: `blood check --all-errors` passes and `blood lint --format=compact` has 0 findings. `blood/blood-lint.json` is unchanged (`allow: unwired_export, clone_in_loop`).
- 0.0.30 adds no changes to derives, meta, `@sealed`, effect lists, refinement or model checking. Those existing Blood features are used where they fit: `@derive(Copy, Eq)` on value records, `@sealed` internal state/result types, `needs`/`fails` effect lists at host boundaries, refinement types `PatchVersion`/`Sha256Hex`/`SettingKey`, and `verify.Model` model checking. The 0.0.30 `pkg/grpc`, `pkg/tar`, `pkg/walk` and `pkg/grammar` fixes do not fit this project because it does not depend on those packages. The AArch64 Clang floor does not apply to this x86_64 Clang 18.1.3 environment.

## Verdict first

**Every Goose area has a Blood port, all 148 Goose test suites map to Blood
tests, the package is green with zero lint findings, and every root CLI route
is wired to a real driver or an exact Goose-native error.** Blood matches
Goose on 39 of 41 synthetic differential cases (the remaining two are Goose
CLI parser rejection bugs) and on 33 of 33 real-game-data differential cases
across downloaded PoE 1 `3.30.0.9.2` and PoE 2 `1.0.1.2.3` builds.
The remaining depth gaps are listed in section 9.

The Blood tree has **271 production `.blood` files (53,546 physical lines)**
and **187 test files (16,314 physical lines, 678 `test` blocks)** across:
`formats`, `game`, `storage`, `tables`, root modules and CLI, `maintainer`,
`profiling`, `gems`, `release`, `knowledge`, `bench`, `passives`,
`modifiers`, `areas`, `source`, `patch_report`, `maps`, `monsters`,
`incursion`, `browser`, `selection` and `support`.

Verified strengths:

- All 148 Goose `*.test.goose` suites are mapped to at least one Blood test
  file (152 mapped test files); every mapped file has at least two tests.
- `table export` output is byte-identical across Blood and the real Goose CLI
  for nine option combinations and two `table find` cases
  (`docs/blood-goose-parity.md`); `parity.blood` passes.
- Table export supports loose files, GGPK archives, bundle indexes, stored and
  Kraken-compressed Ooz chunks, Parquet via Arrow/ZSTD, and shadow staging.
  The Blood `ItemClasses` Parquet file is byte-identical to Goose (`10,443`
  bytes, SHA-256 `bdfe0d52dba91e5737f234bbd3d1473eeaa34e67e564f37d17bd3c2b9b84b20f`).
- C FFI is real and callback-free: Kraken + Brotli, MagickWand + split
  `dds_codec.c` BC1/2/3/7 decoder + PNG output, PCRE2 regex, POSIX staging and
  a dlopen Arrow Parquet plugin. A real Kraken RLE stream (`8c 06 07 ff ff 41`)
  decodes to 262,144 `A`s in `storage/storage_tests.blood`; truncated/corrupt
  streams are rejected.
- Gem pipeline is real: 30-table `GEM_TABLES` plan, storage/game loader,
  CSD stat/quality/section projection, `gem find` on the gem catalogue loader,
  `gem check/inspect/export/package` behaviour, and package temp-staging with
  draft, manifest and PNG artwork output.
- Bulk CLI drivers run real draft generation from loose/extracted data:
  `.it` inheritance, PoE 1 currency/outcome/soulcore/charm/waystone handling,
  CSD stat rendering with quantifier tables, passive/mastery artwork
  (DDS/MD5SUM), map atlas, expanded module topics and all batch families with
  transactional staging, `--wiki-titles`, fail-fast and report fields.
- `routes.blood` was split from a 1,508-line monolith into focused
  `routes_*.blood` modules (95-line dispatcher); seven `cli_*.blood` drivers
  share `root/cli_support.blood` (428 lines), `root/cli_table_loader.blood`
  (158 lines) and `root/cli_artwork.blood` (175 lines) for options, table
  loading, publishing, staged artwork and errors.
- `blood/ffi/lib/*` and `blood/pypoe_blood` are no longer tracked by git; they
  are ignored and rebuilt from source by `tools/blood/build-ffi.sh` /
  `setup-toolchain.sh`. The Parquet plugin discovers its Arrow runtime
  relative to `$ORIGIN/arrow`, with no workspace-absolute RPATH.
- Refinement types and model checking are used in production/test code
  (section 7): `PatchVersion`, `Sha256Hex`, `SettingKey`, a 341-state
  `verify.Model` with a caught negative witness, and 13 property tests.
- `blood lint` exits 0 with **zero findings** (all 3,737 original advice
  findings fixed with idiomatic Blood; no config widening or suppression).
  Per-rule counts at the start of the cleanup (`8969a662`) and at HEAD:

  | Lint rule | Start | Left |
  |---|---:|---:|
  | `needless_clone` | 3,522 | 0 |
  | `unmarked_copy` | 70 | 0 |
  | `bool_param_flag` | 49 | 0 |
  | `manual_for_else` | 35 | 0 |
  | `swappable_str_params` | 32 | 0 |
  | `unused_needs` | 14 | 0 |
  | `unused_fails` | 7 | 0 |
  | `shadowed_param` | 2 | 0 |
  | `large_copy_struct` | 2 | 0 |
  | `map_double_probe` | 1 | 0 |
  | `loop_transient_buffer` | 1 | 0 |
  | `discarded_allocating_call` | 1 | 0 |
  | `clone_then_clear` | 1 | 0 |
  | **Total** | **3,737** | **0** |

  The last 34 findings (16 `swappable_str_params`, 7 `bool_param_flag`,
  8 `needless_clone` in `release/builder.blood`, 2 `unused_needs`, 1
  `unused_fails`) are fixed in `399cf74f` with named structs/newtypes and
  call-site updates across root, gems and tests; the HEAD tree is zero.

## 1. What `refactor/goose` contains

| Area | Files | Notes |
|---|---:|---|
| `goose/` source | 451 `.goose` | 65,152 lines: 50,907 production and 14,245 in 148 `*.test.goose` suites |
| `goose/data/` + `goose/game/data/` + `goose/gems/*.tsv` | 24 | byte-identical copies in `blood/data/` where applicable |
| `goose/**/*.c`, `*.h` | 14 | C adapters (retained/replaced by Blood FFI) |
| Goose test suites | 148 | `*.test.goose`, discovered by `goose-test` |
| `tools/` | Blood tooling plus shared Goose tools | inventory in `docs/blood-tools-parity.md` |
| `docs/` | 35 docs/assets | 27 Goose docs plus 8 Blood reports/evidence |

Goose test suites by owner: root `tests` 65, `maintainer` 29, `profiling` 20,
`passives` 5, `formats` 4, `knowledge` 4, `release` 3, `maps` 3, `monsters` 3,
`modifiers` 3, `incursion` 2, and one each for `areas`, `browser`, `game`,
`patch_report`, `selection`, `storage`, `tables` (**148 total**).

## 2. What the Blood branch mirrors

Counts are physical lines from the working tree; `*_tests.blood` files are
tests, all other `.blood` files are production code. Totals:
**271 production files / 53,546 lines**, **187 test files / 16,314 lines**,
**678 test blocks**.

| Area | Prod files | Prod lines | Test files | Test lines | Tests |
|---|---:|---:|---:|---:|---:|
| `(top-level)` | 3 | 393 | 1 | 134 | 2 |
| `areas` | 1 | 846 | 1 | 87 | 2 |
| `bench` | 17 | 1,920 | 1 | 286 | 15 |
| `browser` | 1 | 106 | 1 | 24 | 2 |
| `formats` | 9 | 1,933 | 9 | 1,069 | 43 |
| `game` | 12 | 3,180 | 6 | 1,300 | 42 |
| `gems` | 18 | 5,344 | 2 | 1,019 | 35 |
| `incursion` | 2 | 149 | 2 | 93 | 5 |
| `knowledge` | 11 | 2,039 | 4 | 287 | 11 |
| `maintainer` | 44 | 7,681 | 30 | 1,711 | 71 |
| `maps` | 3 | 180 | 3 | 118 | 6 |
| `modifiers` | 3 | 394 | 3 | 196 | 8 |
| `monsters` | 1 | 338 | 3 | 172 | 7 |
| `passives` | 5 | 665 | 5 | 379 | 12 |
| `patch_report` | 1 | 530 | 1 | 66 | 5 |
| `profiling` | 30 | 2,456 | 20 | 709 | 42 |
| `release` | 4 | 2,278 | 3 | 389 | 14 |
| `root` | 95 | 20,198 | 86 | 7,149 | 321 |
| `selection` | 1 | 58 | 1 | 116 | 4 |
| `source` | 1 | 751 | 1 | 199 | 6 |
| `storage` | 5 | 919 | 1 | 260 | 8 |
| `support` | 1 | 32 | 1 | 38 | 2 |
| `tables` | 3 | 1,117 | 2 | 519 | 15 |
| **Total** | **271** | **53,546** | **187** | **16,314** | **678** |

Per-area state:

- `formats`, `game`, `storage`, `tables`: full readers/writers with real FFI;
  tables cover loose/GGPK/bundle/staging/JSON/Parquet.
- `root`: full CLI parser/dispatch, table commands, `config`, `unique`,
  `site`, `build verify`, schema import, gem drivers, and bulk export drivers
  for all routes. Remaining gaps are depth/edge cases, listed below.
- `maintainer`: all 44 production helpers and all 29 Goose suites mapped
  (71 tests).
- `profiling` (20 suites), `gems` (2 suites/24 tests), `release` (3 suites),
  `knowledge`, `bench`, `passives`, `modifiers`, `areas`, `maps`, `monsters`,
  `incursion`, `browser`, `patch_report`, `selection`, `source`, `support`:
  all ported and mapped.
- Cross-cutting design services: `source` provides typed context stack and
  refined patch/SHA boundaries; `root/settings` provides refined setting keys.

## 3. Tests: mapping and counts

- `tools/blood/blood run blood_tools.mapping.main -- --check` reports
  **148 total, 148 mapped, 0 missing**; the generated table is
  `docs/blood-test-mapping.md`.
- **152 Blood test files** contain `// Goose suite:` mapping headers; every
  mapped file has at least two `test` blocks. A test-depth pass strengthened
  43 then 28 small single-test suites (71 files in total).
- `blood test` runs **678 tests**, all passing, with 0 refused and 0 skipped.
- Tests use real Blood functions and real data/FFI where possible; test-only
  fakes are limited to `std.sys` providers and synthetic DAT fixtures built
  from the real Blood schema.
- `docs/blood-goose-matrix.md` records the full 148-suite Goose self-matrix
  (133 pass, 7 fail, 8 compile/link fail). It measures Goose in this VM, not
  Blood differential parity. Known Goose harness failures: missing `lua5.1`
  (`release/catalog`, `release/special_binary`), Goose test-framework
  `invalid it name` (`articles`, `gem_format`), runtime/expectation mismatches
  (`local_client`, `validation`, `replay` optional rows), and 8 compile/link
  failures in generated test C (`arguments`, `textures`, `storage`, `packed`,
  `removals`, `translations`, `workflows`, `profiling/semantic`).

## 4. Output and behavior parity evidence

- `docs/blood-goose-parity.md` (generated by `tools/blood/compare-goose.blood`):
  nine `table export` option sets and two `table find` cases produce identical
  bytes/exit codes for Blood and Goose.
- `tools/blood/parity.blood`: **RESULT PASS** across export/find/missing-dir/help
  and CLI error slices for Blood and Goose.
- `docs/blood-cli-parity.md`: CLI evidence: 73 `rejections.tsv` rows, 514
  `unique export --all` files byte-identical to Goose, temporary-cwd execution,
  completion/config/unique/build-verify/table-catalog/wiki-native errors, and
  the full route list.
- Parquet `ItemClasses` bytes and SHA-256 match Goose; Kraken compressed and
  malformed streams are tested; MagickWand raw DDS and PNG failure paths are
  tested; storage Ooz/Kraken/Brotli and bundle index paths are tested.

## 5. Differential evidence (Blood vs Goose)

`tools/blood/differential.blood -- --write docs/blood-differential.md` generates
synthetic DAT fixtures from `blood/data/schema.tsv` (including the shared bundle index) and runs the Blood release binary and built Goose binary on the
same argv.

Result: **41 cases; Blood = Goose on 39; Blood != Goose on 2.** Detail and file
hashes are in `docs/blood-differential.md`.

The two remaining Blood-vs-Goose differences are both the same Goose CLI
parser bug:

| Case | Cause |
|---|---|
| `skill export` | Blood accepts the documented `--data-dir`/`--patch` options. Goose's parser rejects them with `unrecognized arguments: --data-dir` (and suggests `Did you mean '--data-dir'?`). This is not a Blood regression. |
| `incursion export` | Same Goose parser rejection of documented `--data-dir`/`--patch`; Blood accepts the options. Written reason in `docs/blood-differential.md` Notes. |

The differential suite is synthetic-fixture evidence; real-data evidence is the
separate run below.

**Real game-data differential.** `tools/blood/differential_real.blood` runs 33
cases: the 17 fixture cases on `tests/fixtures/minimal_data/Data/ItemClasses.datc64`
(build `3.30.0.6`, SHA-256 `aa63d34e...b0038`) plus 16 real-fleet cases on
downloaded live builds PoE 1 `3.30.0.9.2` (`../data/poe1/3.30.0.9.2`) and PoE 2
`1.0.1.2.3` (`../data/poe2/1.0.1.2.3`) covering table export, table catalog,
item/mod/passive export, area warnings and gem find/inspect. Result:
**Blood = Goose 33/33.** The CDN serves only live builds on 2027-01-01; requested
`3.30.0.9` and `1.0.0.5.2` return 404. Route evidence in `docs/blood-real-differential.md` records: `gem check`
summary matches Goose exactly (1,443 gems, 1,016 checked, 58 internal, 369
review, 0 errors) and all 1,443 per-record JSON entries are byte-identical; all
1,385 `gem export --all` drafts and `gems.json` match byte-for-byte in a
committed gate case; `item export --all` English PoE 1 and localized PoE 2
(9 languages) match Goose; full PoE 1/PoE 2 passive artwork, all 1,385 gem
drafts and representative area queries run in the committed gate;
`batch export` writes the same 31,190 files and all wiki pages, `pages.jsonl`
and `pages.stream` match Goose byte for byte; Goose parser rejection of
`skill`/`incursion` options, Goose duplicate artwork and DDS package faults,
and the shared Simplified Chinese `Cannot read ClientStrings.` input fault are
recorded in the route table.

## 6. FFI, codecs, storage and build

- `blood/package.blood` declares extern services `StorageCodec`, `TextureCodec`,
  `SelectionRegex`, `TableIo`, `ParquetCodec`, backed by
  `ffi/pypoe_codec.cpp`, `ffi/texture_codec.c`, `ffi/dds_codec.c`,
  `ffi/table_io.cpp`, `selection/regex.c`. No caller-filled codec callback is
  used in the final paths.
- Ooz/Kraken: Kraken `Kraken_Decompress` + Brotli; bundled index, directory and
  chunk decoding; real Kraken RLE fixture and corrupt stream tests.
- Textures: MagickWand loading, BC1/2/3/7 decoder (split `dds_codec.c`), PNG
  writer; tests cover real DDS fixtures, odd dimensions, raw DDS fallback and
  PNG destination failures.
- Tables: JSON/loose/GGPK/bundle index export, Arrow/ZSTD Parquet plugin,
  staging/shadow checks, and `table catalog` output.
- Build: `tools/blood/build-ffi.sh` rebuilds archives/plugin from source and
  bundles the plugin's Arrow runtime under `blood/ffi/lib/arrow` with an
  `$ORIGIN/arrow` RUNPATH; `tools/blood/setup-toolchain.sh` drives toolchain,
  FFI and wrapper setup. Generated `blood/ffi/lib/*` and `blood/pypoe_blood`
  are git-ignored build outputs; the Arrow SDK is unpacked under
  `.cache/blood-ffi/arrow` when rebuilding.

## 7. Design departures from Goose and why

- **Effects and services instead of ambient host calls.** Functions declare
  `needs { std.sys.Fs, std.sys.Stdio, std.sys.Env }` and `fails { ... }`;
  host access is provided at the root; tests provide `std.sys.Host`/`MemFs`.
  FFI is declared as extern services rather than build-file C adapters.
- **Refinement types at boundaries.** `source/source.blood` defines
  `PatchVersion = str where patch_text_ok(self)` and `Sha256Hex = str where
  sha_text_ok(self)` with safe constructors and typed pinning/digest APIs.
  `root/settings.blood` defines `SettingKey = str where setting_key_rule(self)`
  with typed settings helpers. Tests compare refined constructors with byte
  validators and round-trip typed values.
- **Model checking.** `root/model_tests.blood` implements
  `verify.Model<ProfileParseState, ProfileLine>` over all sequences of up to
  four profile lines (341 states), checking error/path and language-precedence
  invariants against the real parser, plus a deliberately wrong model that
  must fail with a two-step witness. This is bounded state-space checking, not
  a proof of all stateful subsystems.
- **Owned values, typed errors, sums, generics, patterns.** Owned `str`/`Vec`
  values replace arenas/out-params/borrowed views; typed error enums
  (`TableError`, `RootError`, `SourceError`, etc.), `Option`/`Result`, enums,
  generic `Vec`/`Map` helpers, exhaustive `match` and slices/patterns are used
  throughout. Blood has no imports in this version, so cross-module calls use
  full namespace paths.
- **Property tests with shrinking.** Thirteen `verify.property` tests cover
  pure algorithms, including refined inputs.
- **Runtime data reads instead of `embed_file`.** Data is read from
  `blood/data/` via the Fs service, resolving relative to the executable or
  working directory; bundled CLI data works outside the repo root.
- **CLI structure.** `root/routes.blood` is now a 95-line dispatcher over
  `routes_parse`, `routes_validate`, `routes_unique`, `routes_config`,
  `routes_site`, `routes_tui`, `routes_build`; `cli.blood` reuses
  `root.load_command`; seven `cli_*.blood` drivers share
  `root/cli_support.blood`. The `ci_*` and `cmp_*` bulk drivers now share
  the `cs_candidate_blobs` storage lookup, bulk decode path, column/linked/list
  access, draft publication and staged artwork/checksum/PNG export through one
  completion helper; catalog table loading uses the same candidate lookup.
  Compatibility wrappers remain only where external root files call them.
- **Split route modules.** The four mixed route files are separated into
  discovery/model, projection/render and IO modules with one compatibility
  dispatcher each: `cli_item` (dispatch/helpers 143, discovery 251, projection
  render 142, export driver 656, publication IO 16), `cli_mod_passive` (IO 153,
  model 253, render 509), `modules` (types 18, format 354, projection 771,
  driver/loaders 125), `cli_map_module_batch` (dispatch 52, IO 584, model 230),
  plus the earlier `cli_support`/`cli_table_loader`/`cli_artwork` split. Route
  behavior stayed identical: check/lint 0 findings, 678/678 tests and the
  39/41 differential stayed green after every split commit.
- **Remaining design debt.** `routes_parse` still owns option parsing and
  some CLI-wide helpers; bulk drivers still carry data-specific projection
  helpers. There are no remaining tracked build binaries or workspace-absolute
  RPATHs.

## 8. Tools, scripts and docs

- **Goose comparison toolchain**: `tools/goose-toolchain/setup-toolchain.sh`
  downloads prebuilt Goose v2026.6, unpacks Ubuntu 24.04 dev packages into a
  private sysroot, downloads/verifies Kraken/LZNA/BitKnit 0.0.8 sources, repairs dev symlinks,
  writes `tools/goose-toolchain/goose` and `cc`, and supports
  `goose install-ooz`.
- **Blood tooling** (`tools/blood/`): `setup-toolchain.sh`, `build-ffi.sh`
  (rebuild FFI archives/plugin + Arrow runtime), `blood`/`clang` wrappers,
  `check.sh` (check/test/lint/build), `ci.sh` (Blood CI gate), and the Blood tools
  package in `toolkit/` (`common_io.blood`, `common_format.blood`,
  `fixture.blood`, `benchmark_cases.json`, `differential_cases.json`, one module
  per tool, and split benchmark measure/systems/system-report/stats/results/
  report modules) declared in the root `workspace.blood`. Canonical commands run
  package entries such as `tools/blood/blood run blood_tools.differential.main`.
  The old `parity.blood`, `compare-goose.blood`, `differential.blood`,
  `differential_real.blood`, `benchmark.blood`, `goose-suite-times.blood` and
  `mapping.blood` paths remain compatibility shims around the same entries. The
  package `fixture.blood` module regenerates synthetic DAT fixtures from
  `blood/data/schema.tsv`; differential runs build their fixture tree, and
  `blood_tools.differential.main -- --build-benchmark-fixtures DIR` builds the
  benchmark fixture tree (no checked-in fixture directories). The benchmark
  shares the package's process, format and fixture helpers instead of
  duplicating them.
- **Docs**: `docs/blood-port-report.md` (this report),
  `docs/blood-test-mapping.md` (generated 148-suite mapping),
  `docs/blood-goose-parity.md` (generated table parity),
  `docs/blood-goose-matrix.md` (Goose self-matrix),
  `docs/blood-cli-parity.md` (CLI evidence),
  `docs/blood-differential.md` (Blood vs Goose cases),
  `docs/blood-real-differential.md` (real game-data differential),
  `docs/blood-vs-goose-benchmark.md` (same-machine release benchmark),
  `docs/blood-tools-parity.md` (tools/docs inventory and disposition).
- **Tools/docs scope**: `docs/blood-tools-parity.md` maps Blood tool scripts
  and 35 docs: Blood-specific tools under `tools/blood/`, shared/inherited
  Goose tooling (CI scripts, `goose-analyze`, vendored lint tree) retained
  as-is, and 27 inherited Goose docs. Goose shared tools and docs are not
  rewritten in Blood; the remaining gap is stated there explicitly.

## 9. Open items and what is needed from Fábio

1. **OS subprocess batch workers.** Batch families now run through an
   in-process `BatchTask`/`BatchWorker`/`BatchWorkerOutcome` abstraction with
   transactional staging, deterministic order/counter handling and atomic
   promotion; tests cover promotion, rejection and collision rollback. True OS
   subprocess isolation is still not implemented (`std.sys.Process`/worker
   protocol). Module and batch fixture output matches Goose, including 532
   pages plus `pages.jsonl` and `pages.stream`.
2. **Gem depth.** Empty `tags`/`gem_tags`, equipment restrictions,
   static/level progression rows, missing-description review and package
   `ItemVisualIdentity` handling match Goose on the differential fixture.
   Command-gem `ArchiveCommand` capture, `resolve_command_ids`
   (`MinionType`, `MonsterVarieties`, `summons.tsv`, commandable-skill offset
   and cleric actions), export/package command effects and automatic
   `fetch_manifest_sha256` are now implemented and tested. `gem package` stays
   local-index only and does not download uncached bundles.
3. **Artwork and PoE 2 skill variants.** Item/passive/mastery PNG composition
   (`art_crop_top_left`, `art_flask`, `artwork_png`, `--image-format png`) is
   ported; DDS alias chains and Brotli-compressed DDS are resolved through
   `formats.resolve_dds`/`artwork_png_source` for item, passive and mastery
   artwork and tested with a real BC7 DDS payload. The release binary needs the
   MagickWand runtime environment. Skill PoE 2 gem-backed effect filtering and
   column/name fallbacks are covered by `cli_skill_tests`; the committed 33-case
   real gate covers the selected live PoE 2 item, passive, mod, table and gem
   outputs, while unmeasured schema variants are not claimed.
4. **Driver duplication.** `cli_item.blood` (`ci_*`) and
   `cli_mod_passive.blood` (`cmp_*`) now share candidate storage lookup in
   `root/cli_table_loader.blood`, column/linked/list access and draft
   publication in `root/cli_support.blood`, and artwork staging/checksum/PNG
   export in `root/cli_artwork.blood`. Artwork is written to a sibling staging
   directory and published only after drafts succeed, with destination-overlap
   checks; the item artwork test asserts that a blocked destination leaves no
   draft behind, and the mod/passive publication test checks staged artwork
   publication and failure cleanup. Compatibility wrappers remain only for
   callers outside those two files.
5. **Real game-data route parity (live builds downloaded).** Downloaded real
   builds live outside git under `../data/poe1/3.30.0.9.2` (index 75,407,891
   bytes, 32 bundles, 968 tables) and `../data/poe2/1.0.1.2.3` (index
   142,913,843 bytes, 785 bundles, 1,098 tables), with index-driven download
   and `goose build verify` rc=0 for both. `differential_real.blood` covers 33
   cases (17 repository fixture cases plus 16 real-fleet PoE 1/PoE 2 cases),
   all byte-identical: Blood = Goose 33/33. Committed and prior route evidence
   covers `gem check` summary (1,443 gems, 1,016 checked, 58 internal, 369
   review, 0 errors; 269/171/7 common findings; all 1,443 JSON records
   byte-identical), all 1,385 `gem export --all` drafts and `gems.json`, full
   PoE 1/PoE 2 passive artwork, English PoE 1 and localized PoE 2 (9 languages)
   `item export --all`, `batch export` (31,190 files and wiki pages), and table
   exports for 11 languages. Goose's parser rejects documented `skill`/`incursion`
   `--game`/`--data-dir`; `gem package` DDS decode fails equally in both with
   `Invalid or unsupported DDS texture`; Goose duplicate artwork failures are
   recorded in the route table; Simplified Chinese `Cannot read ClientStrings.`
   is a shared input fault. Requests `3.30.0.9` and `1.0.0.5.2` return 404 on the
   live patch CDN; only the live hotfix builds above exist. Real cache now has
   489 PoE 1 bundles (469.6 MB) and 785 PoE 2 bundles (1,090.3 MB), including 134
   localized bundles and resolved artwork bundles; `manifest.files` matches disk
   exactly and `goose build verify` reports `cache complete` for both builds.
   Goose artwork duplicate, DDS package and parser faults are recorded in the
   route table and `docs/blood-real-differential.md`.
6. **Goose suite results and failures.** The whole-suite 900 s cut was replaced
   with a bounded per-suite run: all 148 suites attempted with a 20 s per-suite
   bound (28 s outer guard, 4 parallel jobs). After adding `.cache/arrow-sdk`
   to `LD_LIBRARY_PATH`, the final benchmark run gives **115 passed, 16 timed out
   at 20 s, 17 failed**; bounded runner wall time **357.46 s**; sum of per-suite
   times **1,400.97 s**. Earlier runs varied with runner load and warm Go
   compiler caches (115-123 passed); the suite failures and timeouts are Goose
   harness/source/environment faults, not Blood faults. Every suite, its time
   and status is in `docs/goose-suite-times.md` (raw data:
   `.cache/benchmark/goose_suites.json`).
   The failed suites are Goose-side harness/source failures: native compile/link
   failures, framework/source assertion failures, and fixture/environment
   mismatches (DDS decode, missing Lua, missing parquet plugin, snapshot drift).
   The timed-out suites are compile-bound Goose native suites that exceed the
   20 s bound before assertions run; the exact failed/timed-out sets vary with
   compiler-cache warmth and runner load. Full per-suite evidence, status and
   output notes are in `docs/goose-suite-times.md`.
7. **Optional network capabilities.** Full `build download`, live `wiki`
   login/publish/verify/compare/audit, and upstream `schema generate` need
   network access/credentials/approval; current behavior matches Goose native
   unavailability.
8. **Tools/docs scope (resolved).** Shared Goose CI/helper tools and the 27
   inherited Goose docs remain Goose-side; the Blood gate is `tools/blood/ci.sh`
   and `docs/blood-tools-parity.md` records every disposition. No Blood rewrite
   of the shared Goose oracle, CI or analysis tooling is required.
9. **Design debt.** Large renderers were split along real seams
   (`cli_mod_passive_render` into box/mod/passive modules, `cli_item_export`
   into CLI and item projection, `modules_export` into families and keywords,
   `stat_lines` into text helpers and stat rendering), all public shims were
   removed, and production lines dropped below the round-8 baseline. Dead gem
   archive helper functions were removed; the uncut
   test now builds a real `GemData` fixture and checks `capture_gem_source`
   records, references and diagnostics. `unique find` uses the single full
   `std.json` parser for the 504 KB embedded snapshot; a duplicate fast scanner
   was removed to keep one JSON grammar. The zero-copy `std.json.Cursor` loader
   and pre-folded alias arrays make `unique find` faster than Goose (1.62x).

## 10. Benchmark: Blood vs Goose (same machine, release builds)

Full method and per-case details are in `docs/blood-vs-goose-benchmark.md`;
the standalone document is generated by
`tools/blood/blood run blood_tools.benchmark.main -- --measure-systems --write docs/blood-vs-goose-benchmark.md`.
The same tables are reproduced below.

## Machine and binaries

- Platform: `Linux` (`x86_64`), kernel `7.0.0-38-generic`
- CPU: AMD Ryzen 7 3800X 8-Core Processor (4 logical CPUs)
- Memory: 15.6 GiB
- Blood toolchain: `0.0.30`; binary: `PyPoE 2.0.0` via `tools/blood/blood build --release`
- Goose: `PyPoE 2.0.0` via `tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`
- ImageMagick note: Blood uses the unpacked ImageMagick 6 `libMagickWand-6.Q16`; Goose dynamically
  loads an ImageMagick 7 soname. This VM exposes the ABI-compatible symbols through
  `.cache/benchmark/magick7/libMagickWand-7.Q16HDRI.so.10` for Goose. Both ports call the
  same ImageMagick 6 codec library; PNG byte hashes are checked equally.

## Method

- Warm best-of-5 wall time: one verification/warmup run, then five fresh workdir runs; the minimum wall time is reported in milliseconds.
- Startup: warm best-of-5 wall time for `--version`; Blood **3.41 ms**, Goose **8.40 ms**.
  The same measured startup baseline applies to every CLI case (the two columns repeat it so each row is self-contained).
- Fresh work directory per run; output directories never pre-exist. Placeholders `{OUT}`, `{OUTFILE}`, `{OUTIMG}`, `{CFG}`, `{TMPCACHE}` and `{SCHEMA}` are per-implementation work paths and normalized before hashing stdout/stderr.
- Fixture provenance: synthetic tree generated on demand from `blood/data/schema.tsv` into `.cache/benchmark/fixture` by `differential.blood -- --build-benchmark-fixtures`, plus item, passive and mastery DDS artwork with an alias file and a Brotli-compressed DDS payload. Real-data table cases use `tests/fixtures/minimal_data/Data/ItemClasses.datc64` (22,081 bytes, build 3.30.0.6, SHA-256 `aa63d34e...b0038`).
- Real-fleet provenance (group `real`): downloaded live builds stored outside git under `../data/poe1/3.30.0.9.2` and `../data/poe2/1.0.1.2.3` (the patch CDN serves only live builds; requested `3.30.0.9` and `1.0.0.5.2` return 404). The real rows sit next to the fixture rows in the same table.
- Ratio = Goose wall ms / Blood wall ms. A ratio above 1.00 means Blood is faster; below 1.00 means Goose is faster.

## Results

| Group | Case | Blood ms | Goose ms | Ratio (G/B) | Blood RSS MiB | Goose RSS MiB | Blood startup ms | Goose startup ms | Equal hash |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| cli | version | 2.92 | 7.58 | 2.60 | 5.55 | 11.34 | 3.41 | 8.40 | yes |
| cli | help | 2.91 | 8.01 | 2.75 | 5.99 | 11.25 | 3.41 | 8.40 | yes |
| cli | config show | 2.69 | 8.18 | 3.05 | 6.32 | 11.92 | 3.41 | 8.40 | yes |
| cli | config get language | 2.48 | 7.51 | 3.03 | 6.09 | 11.82 | 3.41 | 8.40 | yes |
| cli | config set | 7.04 | 10.66 | 1.51 | 6.29 | 11.93 | 3.41 | 8.40 | yes |
| cli | config unset | 2.44 | 6.78 | 2.77 | 5.97 | 11.60 | 3.41 | 8.40 | yes |
| unique | unique find | 5.93 | 9.58 | 1.62 | 7.01 | 14.53 | 3.41 | 8.40 | yes |
| unique | unique export lua | 9.54 | 10.20 | 1.07 | 7.21 | 14.32 | 3.41 | 8.40 | yes |
| unique | unique export wikitext | 6.03 | 12.17 | 2.02 | 7.03 | 14.53 | 3.41 | 8.40 | yes |
| table | table find real | 5.03 | 9.20 | 1.83 | 6.04 | 12.95 | 3.41 | 8.40 | yes |
| table | table find all real | 4.39 | 8.87 | 2.02 | 6.53 | 12.84 | 3.41 | 8.40 | yes |
| table | table find missing | 4.43 | 9.14 | 2.06 | 6.36 | 12.62 | 3.41 | 8.40 | yes |
| table | table export real default | 7.69 | 11.44 | 1.49 | 8.20 | 14.23 | 3.41 | 8.40 | yes |
| table | table export real compact | 8.09 | 12.89 | 1.59 | 8.28 | 13.99 | 3.41 | 8.40 | yes |
| table | table export real objects | 7.09 | 10.25 | 1.45 | 8.36 | 14.01 | 3.41 | 8.40 | yes |
| table | table export real ascii | 8.04 | 10.98 | 1.37 | 8.27 | 14.13 | 3.41 | 8.40 | yes |
| table | table export real record-length | 8.29 | 11.08 | 1.34 | 8.36 | 13.98 | 3.41 | 8.40 | yes |
| table | table export real virtual-fields | 8.20 | 8.44 | 1.03 | 8.55 | 14.09 | 3.41 | 8.40 | yes |
| table | table export real objects+compact+ascii | 6.82 | 8.30 | 1.22 | 8.31 | 14.05 | 3.41 | 8.40 | yes |
| table | table export real output file | 6.09 | 7.23 | 1.19 | 8.29 | 14.10 | 3.41 | 8.40 | yes |
| table | table export real output dir | 1.44 | 6.25 | 4.35 | 5.12 | 10.81 | 3.41 | 8.40 | yes |
| table | table export real parquet | 15.83 | 18.24 | 1.15 | 40.98 | 29.81 | 3.41 | 8.40 | yes |
| table | table export fixture default | 12.58 | 11.70 | 0.93 | 8.64 | 14.28 | 3.41 | 8.40 | yes |
| table | table catalog | 16.34 | 14.04 | 0.86 | 8.97 | 16.92 | 3.41 | 8.40 | yes |
| schema | schema generate | 7.70 | 7.64 | 0.99 | 6.65 | 12.79 | 3.41 | 8.40 | yes |
| build | build verify | 2.16 | 6.63 | 3.07 | 5.68 | 11.16 | 3.41 | 8.40 | yes |
| build | build download offline | 2.01 | 6.19 | 3.08 | 5.77 | 10.68 | 3.41 | 8.40 | yes |
| start | start | 1.94 | 7.85 | 4.06 | 5.88 | 12.97 | 3.41 | 8.40 | yes |
| item | item find | 3.14 | 10.09 | 3.21 | 7.46 | 13.95 | 3.41 | 8.40 | yes |
| item | item export wikitext | 4.94 | 13.74 | 2.78 | 7.85 | 14.55 | 3.41 | 8.40 | yes |
| item | item export lua | 6.54 | 15.33 | 2.34 | 7.55 | 14.78 | 3.41 | 8.40 | yes |
| item | item export png item+flask composition | 12.00 | 24.62 | 2.05 | 14.61 | 21.43 | 3.41 | 8.40 | yes |
| item | item export dds | 5.80 | 14.85 | 2.56 | 7.70 | 14.87 | 3.41 | 8.40 | yes |
| item | item export md5sum | 9.59 | 17.37 | 1.81 | 7.56 | 17.00 | 3.41 | 8.40 | yes |
| mod | mod export fixture | 13.66 | 12.48 | 0.91 | 7.58 | 14.31 | 3.41 | 8.40 | yes |
| mod | mod export lua | 12.10 | 12.51 | 1.03 | 7.42 | 14.08 | 3.41 | 8.40 | yes |
| passive | passive export fixture | 13.17 | 16.51 | 1.25 | 7.43 | 14.06 | 3.41 | 8.40 | yes |
| passive | passive export png alias+brotli | 17.46 | 20.40 | 1.17 | 13.51 | 20.99 | 3.41 | 8.40 | yes |
| mastery | mastery export fixture | 6.25 | 10.43 | 1.67 | 7.66 | 13.77 | 3.41 | 8.40 | yes |
| mastery | mastery export png alias+brotli | 10.82 | 21.29 | 1.97 | 14.19 | 20.18 | 3.41 | 8.40 | yes |
| ascendancy | ascendancy export | 5.95 | 13.48 | 2.27 | 7.17 | 13.18 | 3.41 | 8.40 | yes |
| area | area export | 14.10 | 11.15 | 0.79 | 7.55 | 13.61 | 3.41 | 8.40 | yes |
| monster | monster export | 7.28 | 14.87 | 2.04 | 7.38 | 13.71 | 3.41 | 8.40 | yes |
| map | map export series | 2.73 | 10.82 | 3.97 | 5.83 | 10.75 | 3.41 | 8.40 | yes |
| module | module export tags | 6.88 | 11.00 | 1.60 | 7.36 | 13.32 | 3.41 | 8.40 | yes |
| batch | batch export fixture | 59.68 | 107.88 | 1.81 | 11.32 | 14.46 | 3.41 | 8.40 | yes |
| gem | gem find | 5.19 | 14.37 | 2.77 | 7.71 | 13.50 | 3.41 | 8.40 | yes |
| gem | gem check | 7.88 | 13.83 | 1.76 | 7.79 | 14.85 | 3.41 | 8.40 | yes |
| gem | gem export projection | 7.38 | 10.91 | 1.48 | 7.87 | 14.62 | 3.41 | 8.40 | yes |
| gem | gem inspect | 6.60 | 12.46 | 1.89 | 7.90 | 16.51 | 3.41 | 8.40 | yes |
| gem | gem package | 7.42 | 10.87 | 1.46 | 8.39 | 15.05 | 3.41 | 8.40 | yes |
| wiki | wiki compare native error | 2.79 | 8.64 | 3.09 | 6.02 | 10.70 | 3.41 | 8.40 | yes |
| wiki | wiki audit native error | 3.05 | 8.69 | 2.85 | 5.65 | 10.59 | 3.41 | 8.40 | yes |
| cli | reject repeated option | 2.97 | 9.67 | 3.25 | 5.82 | 10.54 | 3.41 | 8.40 | yes |
| route help | route help: start | 2.80 | 7.97 | 2.85 | 5.69 | 11.12 | 3.41 | 8.40 | yes |
| route help | route help: tui table | 2.46 | 10.24 | 4.15 | 5.84 | 11.45 | 3.41 | 8.40 | yes |
| route help | route help: config show | 4.29 | 9.08 | 2.12 | 5.73 | 11.28 | 3.41 | 8.40 | yes |
| route help | route help: config get | 3.48 | 11.22 | 3.22 | 5.79 | 11.01 | 3.41 | 8.40 | yes |
| route help | route help: config set | 3.66 | 12.40 | 3.39 | 5.83 | 11.47 | 3.41 | 8.40 | yes |
| route help | route help: config unset | 3.21 | 10.71 | 3.34 | 5.80 | 11.11 | 3.41 | 8.40 | yes |
| route help | route help: unique find | 2.23 | 8.52 | 3.82 | 5.79 | 11.29 | 3.41 | 8.40 | yes |
| route help | route help: unique export | 2.98 | 8.09 | 2.72 | 6.05 | 11.20 | 3.41 | 8.40 | yes |
| route help | route help: item find | 3.91 | 8.32 | 2.13 | 6.01 | 11.32 | 3.41 | 8.40 | yes |
| route help | route help: item export | 2.32 | 9.05 | 3.90 | 6.12 | 11.26 | 3.41 | 8.40 | yes |
| route help | route help: mod export | 2.59 | 8.01 | 3.09 | 5.88 | 11.44 | 3.41 | 8.40 | yes |
| route help | route help: passive export | 3.06 | 8.83 | 2.88 | 5.91 | 11.25 | 3.41 | 8.40 | yes |
| route help | route help: area export | 4.20 | 10.50 | 2.50 | 5.85 | 11.37 | 3.41 | 8.40 | yes |
| route help | route help: ascendancy export | 3.48 | 6.95 | 2.00 | 6.07 | 11.34 | 3.41 | 8.40 | yes |
| route help | route help: skill export | 2.32 | 7.56 | 3.26 | 5.79 | 11.49 | 3.41 | 8.40 | yes |
| route help | route help: monster export | 2.42 | 9.14 | 3.78 | 5.61 | 11.30 | 3.41 | 8.40 | yes |
| route help | route help: mastery export | 2.67 | 7.26 | 2.72 | 5.77 | 11.29 | 3.41 | 8.40 | yes |
| route help | route help: incursion export | 2.46 | 8.53 | 3.46 | 5.93 | 11.35 | 3.41 | 8.40 | yes |
| route help | route help: table find | 2.42 | 7.52 | 3.11 | 5.70 | 11.62 | 3.41 | 8.40 | yes |
| route help | route help: table export | 2.42 | 7.31 | 3.03 | 5.84 | 11.46 | 3.41 | 8.40 | yes |
| route help | route help: table catalog | 2.54 | 7.37 | 2.90 | 6.00 | 11.38 | 3.41 | 8.40 | yes |
| route help | route help: map export | 2.56 | 7.28 | 2.84 | 6.01 | 11.41 | 3.41 | 8.40 | yes |
| route help | route help: module export | 2.44 | 7.50 | 3.07 | 5.74 | 11.32 | 3.41 | 8.40 | yes |
| route help | route help: batch export | 2.66 | 12.10 | 4.55 | 5.79 | 11.27 | 3.41 | 8.40 | yes |
| route help | route help: gem find | 2.71 | 7.20 | 2.66 | 5.82 | 11.60 | 3.41 | 8.40 | yes |
| route help | route help: gem check | 2.46 | 7.66 | 3.12 | 5.82 | 11.41 | 3.41 | 8.40 | yes |
| route help | route help: gem inspect | 2.43 | 7.56 | 3.11 | 5.94 | 11.33 | 3.41 | 8.40 | yes |
| route help | route help: gem export | 2.44 | 7.35 | 3.01 | 5.73 | 11.45 | 3.41 | 8.40 | yes |
| route help | route help: gem package | 2.53 | 8.27 | 3.27 | 6.07 | 11.20 | 3.41 | 8.40 | yes |
| route help | route help: build download | 2.79 | 9.52 | 3.41 | 5.96 | 11.38 | 3.41 | 8.40 | yes |
| route help | route help: build verify | 2.27 | 7.96 | 3.50 | 5.82 | 11.45 | 3.41 | 8.40 | yes |
| route help | route help: schema generate | 2.24 | 6.77 | 3.03 | 5.81 | 11.39 | 3.41 | 8.40 | yes |
| route help | route help: wiki compare | 2.08 | 6.96 | 3.34 | 5.89 | 11.40 | 3.41 | 8.40 | yes |
| route help | route help: wiki review | 2.36 | 6.97 | 2.96 | 5.81 | 11.37 | 3.41 | 8.40 | yes |
| route help | route help: wiki publish | 2.15 | 7.36 | 3.42 | 6.11 | 11.34 | 3.41 | 8.40 | yes |
| route help | route help: wiki verify | 2.33 | 7.30 | 3.13 | 5.94 | 11.39 | 3.41 | 8.40 | yes |
| route help | route help: wiki login | 2.26 | 7.07 | 3.12 | 6.07 | 11.32 | 3.41 | 8.40 | yes |
| route help | route help: wiki audit | 2.34 | 9.11 | 3.90 | 5.91 | 11.42 | 3.41 | 8.40 | yes |
| route help | route help: site export | 2.81 | 7.81 | 2.78 | 5.83 | 11.34 | 3.41 | 8.40 | yes |
| real | real poe1 table export virtual-fields | 104.92 | 83.15 | 0.79 | 28.13 | 24.52 | 3.41 | 8.40 | yes |
| real | real poe1 table export objects compact ascii | 101.71 | 108.37 | 1.07 | 26.84 | 26.84 | 3.41 | 8.40 | yes |
| real | real poe1 item export Fireball | 2217.10 | 461.85 | 0.21 | 182.41 | 123.01 | 3.41 | 8.40 | yes |
| real | real poe1 mod export Strength1 | 6927.11 | 461.00 | 0.07 | 209.24 | 157.29 | 3.41 | 8.40 | yes |
| real | real poe1 passive export lava_lash1 | 8850.27 | 599.73 | 0.07 | 170.56 | 88.13 | 3.41 | 8.40 | yes |
| real | real poe2 table catalog | 29657.00 | 5998.24 | 0.20 | 221.71 | 468.55 | 3.41 | 8.40 | yes |
| real | real poe2 mod export Strength1 | 6770.91 | 405.43 | 0.06 | 181.15 | 116.96 | 3.41 | 8.40 | yes |
| real | real poe2 passive export attributes1 | 8021.49 | 557.14 | 0.07 | 173.75 | 98.96 | 3.41 | 8.40 | yes |
| real | real poe2 gem find Fire | 201.04 | 75.19 | 0.37 | 28.61 | 27.09 | 3.41 | 8.40 | yes |
| real | real poe2 gem inspect Fireball | 5412.52 | 738.35 | 0.14 | 201.23 | 229.65 | 3.41 | 8.40 | yes |
| cli | completion bash | 2.23 | 7.01 | 3.14 | 27.09 | 27.09 | 3.41 | 8.40 | yes |
| cli | completion zsh | 2.21 | 6.97 | 3.15 | 27.09 | 27.09 | 3.41 | 8.40 | yes |
| cli | completion fish | 2.39 | 6.43 | 2.69 | 27.09 | 27.09 | 3.41 | 8.40 | yes |
| cli | completion powershell | 2.21 | 6.36 | 2.88 | 27.09 | 27.09 | 3.41 | 8.40 | yes |

Timed equal-output cases: **107**.

### Verdict

Blood is faster in **93/107** equal-output cases and Goose is faster in **14/107**.
The median Goose/Blood ratio is **2.66x** and the geometric mean is **1.82x**;
excluding startup-dominated `route help` cases the geometric mean is **1.35x**.
Sub-1.00 cases in this run (1.00x entries are parity within measurement noise): table export fixture default (0.93x), table catalog (0.86x), schema generate (0.99x), mod export fixture (0.91x), area export (0.79x), real poe1 table export virtual-fields (0.79x), real poe1 item export Fireball (0.21x), real poe1 mod export Strength1 (0.07x), real poe1 passive export lava_lash1 (0.07x), real poe2 table catalog (0.20x), real poe2 mod export Strength1 (0.06x), real poe2 passive export attributes1 (0.07x), real poe2 gem find Fire (0.37x), real poe2 gem inspect Fireball (0.14x).

Biggest Blood wins: route help: batch export (4.55x), table export real output dir (4.35x), route help: tui table (4.15x).
Biggest Goose wins: real poe2 mod export Strength1 (0.06x), real poe1 mod export Strength1 (0.07x), real poe1 passive export lava_lash1 (0.07x).

### Historical optimization results: before and after

This table preserves an earlier baseline of cases that were slower before the
table-layout/entry-cache/direct-write changes; current per-case results above
are authoritative. The changes cache decoded tables per command, scan
catalogue/schema rows without per-line string copies, cache gem schema layouts,
and write staged batch pages without a synced per-file write. Output hashes
stayed equal for every case.

| Case | Before Blood ms | Before Goose ms | Before G/B | After Blood ms | After Goose ms | After G/B |
|---|---:|---:|---:|---:|---:|---:|
| batch export fixture | 1016.79 | 64.33 | 0.06 | 59.68 | 107.88 | 1.81 |
| table catalog | 67.82 | 13.09 | 0.19 | 16.34 | 14.04 | 0.86 |
| area export | 33.31 | 7.93 | 0.24 | 14.10 | 11.15 | 0.79 |
| gem export projection | 25.39 | 7.26 | 0.29 | 7.38 | 10.91 | 1.48 |
| gem check | 24.97 | 7.19 | 0.29 | 7.88 | 13.83 | 1.76 |
| gem inspect | 26.68 | 8.28 | 0.31 | 6.60 | 12.46 | 1.89 |
| gem package | 28.82 | 9.19 | 0.32 | 7.42 | 10.87 | 1.46 |
| monster export | 24.66 | 7.58 | 0.31 | 7.28 | 14.87 | 2.04 |
| mod export lua | 18.26 | 9.64 | 0.53 | 12.10 | 12.51 | 1.03 |
| mod export fixture | 18.66 | 10.16 | 0.54 | 13.66 | 12.48 | 0.91 |
| passive export png alias+brotli | 20.29 | 16.29 | 0.80 | 17.46 | 20.40 | 1.17 |
| passive export fixture | 15.39 | 13.10 | 0.85 | 13.17 | 16.51 | 1.25 |

Earlier best-of-9/11 checks measured area export 5.57 ms Blood vs 8.50 ms Goose (1.53x), table catalog 13.44 ms vs 12.93 ms (0.96x) and table export real parquet 14.32 ms vs 15.95 ms (1.11x).
Speed-gap checks on the five target cases in this run: `config get language` (3.03x faster than Goose), `unique find` (1.62x faster), `table export real virtual-fields` (1.03x faster), `table export real objects+compact+ascii` (1.22x faster), and `table catalog` (0.86x under VM load; 1.19x in the prior cold run). For `unique find`, Blood keeps one `std.json` grammar: the optimized zero-copy `std.json.Cursor` loader and pre-folded alias arrays closed the gap; a second fast JSON scanner was rejected because it duplicated grammar for about 5 ms. Real-fleet rows sit next to the fixture rows in this table; those bundles are byte-identical but many are Goose-faster because Goose embeds or caches bundle data that Blood re-reads per table. Other sub-1.0 rows are small absolute differences. No new real-fleet row was closed in round 10; ratios shifted with VM load (for example real `table export virtual-fields` measured 0.79x and fixture `table catalog` 0.86x). The remaining Goose-faster rows and RSS losers are accepted for this round; closing them needs one shared parsed bundle index/schema cache across table loads, beyond the production-line budget.

## Excluded cases

| Case | Reason |
|---|---|
| skill export parser bug | Goose rejects documented --data-dir/--patch (parser bug); not equal-output |
| incursion export parser bug | Goose rejects documented --data-dir (parser bug); not equal-output |

No equal-output verification mismatches were found.

## Production code size

Production files exclude `*_tests.blood` and `*.test.goose`. Tokens are counted with a simple lexer.

| Metric | Blood | Goose | Blood / Goose |
|---|---:|---:|---:|
| Production files | 271 | 303 | 0.89x |
| Production lines | 53546 | 50907 | 1.05x |
| Production tokens | 613406 | 823385 | 0.74x |
| Test files | 187 | 148 | 1.26x |
| Test lines | 16314 | 14245 | 1.15x |

## Build, check, test and lint

| Metric | Blood | Goose | Ratio / note |
|---|---:|---:|---|
| release build (both compiler caches cold) | 23.13 s | 168.44 s | G/B 7.28x; Blood: ok (rc 0); Goose: ok (rc 0) |
| check (both compiler caches cold) | 2.60 s | 16.83 s | G/B 6.47x; Blood: ok (rc 0); Goose: ok (rc 0); main package + format check; full 148-suite make check sweep not measured |
| test suite (both compiler caches cold) | 36.05 s | 357.46 s | G/B 9.92x; Blood: ok listed=0 picked=678 executed=678 passed=678 failed=0 skipped=0 refused=0; Goose: bounded runner wall time 357.46 s; 115 passed, 16 timed out at 20.0 s per-suite bound, 17 failed; sum of per-suite times 1400.97 s (148/148 suites attempted; see .cache/benchmark/goose_suites.json) |
| lint (both compiler caches cold) | 2.97 s | 9.05 s | G/B 3.05x; Blood: ok: 0 lint findings; Goose: ok (rc 0); linter build + lint run |

Command notes from the systems run:

Every row clears both compiler caches first: Blood removes `~/.cache/blood/objs`, `~/.cache/blood/v1/ws` and `plan.key`; Goose removes `.cache/goose/home/build`, `.cache/goose/xdg` and `.cache/goose/tmp`. Goose test times are the bounded per-suite Blood runner wall time (`tools/blood/goose-suite-times.blood`), because one whole-suite command exceeds the 1200 s systems bound; the row note also gives the per-suite sum and passed/timed-out/failed counts.

- **build**: Blood `rm -f blood/pypoe_blood; cd blood && ../tools/blood/blood build --release`; Goose `rm -rf .cache/goose/home/build .cache/goose/pypoe; tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`.
- **check**: Blood `cd blood && ../tools/blood/blood check --all-errors`; Goose `tools/goose-toolchain/goose check goose/main.goose --offline; tools/goose-toolchain/goose format --check goose tools/analysis`.
- **test**: Blood `cd blood && ../tools/blood/blood test`; Goose `tools/blood/blood run blood_tools.goose_suite_times.main -- --timeout 20 --jobs 4`.
- **lint**: Blood `cd blood && ../tools/blood/blood lint --format=compact`; Goose `tools/goose-toolchain/goose build tools/vendor/goose-lint/main.goose --offline -o .cache/goose/goose-lint; .cache/goose/goose-lint --deny-warnings goose`.

Raw results are in `.cache/benchmark/results.json` and `.cache/benchmark/systems.json`.

