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
| `cd blood && ../tools/blood/blood build --release` | ok; `blood/pypoe_blood` is 3,578,408 bytes |
| `cd blood && ../tools/blood/blood lint --format=compact` | exits **0**; **0 lint findings** (advice and warnings) |
| `tools/blood/ci.sh all` | **exit 0** — check, 678 tests, lint 0, release build, mapping, parity, synthetic 39/41 (two documented Goose parser faults, generated doc unchanged), real 33/33 |
| `tools/blood/blood run blood_tools.mapping.main -- --check` | **148 total, 148 mapped, 0 missing** |
| `tools/blood/blood run blood_tools.compare_goose.main` | **Result: PASS** (9 valid export cases + 2 find cases) |
| `tools/blood/blood run blood_tools.parity.main` | **RESULT PASS** (Blood vs Goose export/find/missing-dir/help cases) |
| `tools/blood/blood run blood_tools.differential.main -- --write docs/blood-differential.md` | **41 cases: Blood = Goose 39, Blood != Goose 2** — both remaining cases are Goose parser bugs; see section 5 |
| `tools/blood/blood run blood_tools.differential_real.main` | **33 real-data cases: Blood = Goose 33/33** (details in `docs/blood-real-differential.md`) |
| Goose self-matrix (`docs/goose-suite-times.md`) | **122 Goose suites passed, 18 failed, 8 timed out** out of 148 under the bounded 20 s per-suite runner with `.cache/arrow-sdk` in `LD_LIBRARY_PATH`. **This tests Goose itself in this VM; it is not a Blood-vs-Goose differential matrix.** |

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
   to `LD_LIBRARY_PATH`, the final benchmark run gives **122 passed, 8 timed out
   at 20 s, 18 failed**; bounded runner wall time **291.63 s**; sum of per-suite
   times **1,142.02 s**. Earlier runs varied with runner load and warm Go
   compiler caches (119-123 passed); the suite failures and timeouts are Goose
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
   and pre-folded alias arrays make `unique find` faster than Goose (1.51x).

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
- Startup: warm best-of-5 wall time for `--version`; Blood **2.06 ms**, Goose **6.54 ms**.
  The same measured startup baseline applies to every CLI case (the two columns repeat it so each row is self-contained).
- Fresh work directory per run; output directories never pre-exist. Placeholders `{OUT}`, `{OUTFILE}`, `{OUTIMG}`, `{CFG}`, `{TMPCACHE}` and `{SCHEMA}` are per-implementation work paths and normalized before hashing stdout/stderr.
- Fixture provenance: synthetic tree generated on demand from `blood/data/schema.tsv` into `.cache/benchmark/fixture` by `differential.blood -- --build-benchmark-fixtures`, plus item, passive and mastery DDS artwork with an alias file and a Brotli-compressed DDS payload. Real-data table cases use `tests/fixtures/minimal_data/Data/ItemClasses.datc64` (22,081 bytes, build 3.30.0.6, SHA-256 `aa63d34e...b0038`).
- Real-fleet provenance (group `real`): downloaded live builds stored outside git under `../data/poe1/3.30.0.9.2` and `../data/poe2/1.0.1.2.3` (the patch CDN serves only live builds; requested `3.30.0.9` and `1.0.0.5.2` return 404). The real rows sit next to the fixture rows in the same table.
- Ratio = Goose wall ms / Blood wall ms. A ratio above 1.00 means Blood is faster; below 1.00 means Goose is faster.

## Results

| Group | Case | Blood ms | Goose ms | Ratio (G/B) | Blood RSS MiB | Goose RSS MiB | Blood startup ms | Goose startup ms | Equal hash |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| cli | version | 2.00 | 6.16 | 3.07 | 5.88 | 11.48 | 2.06 | 6.54 | yes |
| cli | help | 2.02 | 6.69 | 3.32 | 5.79 | 11.85 | 2.06 | 6.54 | yes |
| cli | config show | 2.42 | 7.12 | 2.94 | 5.82 | 13.11 | 2.06 | 6.54 | yes |
| cli | config get language | 2.20 | 7.35 | 3.34 | 6.11 | 12.34 | 2.06 | 6.54 | yes |
| cli | config set | 3.84 | 7.92 | 2.06 | 6.02 | 13.30 | 2.06 | 6.54 | yes |
| cli | config unset | 1.87 | 5.99 | 3.19 | 6.09 | 13.11 | 2.06 | 6.54 | yes |
| unique | unique find | 5.27 | 7.94 | 1.51 | 7.05 | 15.69 | 2.06 | 6.54 | yes |
| unique | unique export lua | 4.80 | 8.11 | 1.69 | 7.15 | 15.71 | 2.06 | 6.54 | yes |
| unique | unique export wikitext | 4.42 | 7.83 | 1.77 | 7.15 | 15.61 | 2.06 | 6.54 | yes |
| table | table find real | 3.83 | 7.19 | 1.88 | 6.36 | 13.04 | 2.06 | 6.54 | yes |
| table | table find all real | 3.67 | 7.27 | 1.98 | 6.15 | 13.20 | 2.06 | 6.54 | yes |
| table | table find missing | 3.77 | 7.52 | 1.99 | 6.32 | 13.36 | 2.06 | 6.54 | yes |
| table | table export real default | 6.39 | 8.23 | 1.29 | 8.28 | 14.39 | 2.06 | 6.54 | yes |
| table | table export real compact | 6.49 | 7.19 | 1.11 | 8.17 | 15.21 | 2.06 | 6.54 | yes |
| table | table export real objects | 6.33 | 7.48 | 1.18 | 8.36 | 15.29 | 2.06 | 6.54 | yes |
| table | table export real ascii | 5.98 | 7.73 | 1.29 | 8.25 | 14.72 | 2.06 | 6.54 | yes |
| table | table export real record-length | 5.76 | 7.44 | 1.29 | 8.21 | 15.15 | 2.06 | 6.54 | yes |
| table | table export real virtual-fields | 5.72 | 7.49 | 1.31 | 8.20 | 14.80 | 2.06 | 6.54 | yes |
| table | table export real objects+compact+ascii | 5.88 | 7.61 | 1.29 | 8.27 | 15.32 | 2.06 | 6.54 | yes |
| table | table export real output file | 5.63 | 6.92 | 1.23 | 8.31 | 15.21 | 2.06 | 6.54 | yes |
| table | table export real output dir | 1.44 | 5.98 | 4.16 | 5.26 | 12.33 | 2.06 | 6.54 | yes |
| table | table export real parquet | 13.96 | 16.55 | 1.19 | 40.90 | 31.04 | 2.06 | 6.54 | yes |
| table | table export fixture default | 7.76 | 7.73 | 1.00 | 8.45 | 15.51 | 2.06 | 6.54 | yes |
| table | table catalog | 10.95 | 13.02 | 1.19 | 9.11 | 17.98 | 2.06 | 6.54 | yes |
| schema | schema generate | 5.54 | 6.67 | 1.20 | 6.35 | 13.89 | 2.06 | 6.54 | yes |
| build | build verify | 1.73 | 6.26 | 3.61 | 5.74 | 12.55 | 2.06 | 6.54 | yes |
| build | build download offline | 1.84 | 5.99 | 3.26 | 5.69 | 11.16 | 2.06 | 6.54 | yes |
| start | start | 1.87 | 7.60 | 4.06 | 5.87 | 13.86 | 2.06 | 6.54 | yes |
| item | item find | 3.03 | 9.78 | 3.23 | 7.44 | 15.09 | 2.06 | 6.54 | yes |
| item | item export wikitext | 7.62 | 14.64 | 1.92 | 7.73 | 15.91 | 2.06 | 6.54 | yes |
| item | item export lua | 5.37 | 13.94 | 2.60 | 7.70 | 15.80 | 2.06 | 6.54 | yes |
| item | item export png item+flask composition | 9.85 | 21.16 | 2.15 | 14.90 | 22.48 | 2.06 | 6.54 | yes |
| item | item export dds | 6.01 | 14.08 | 2.34 | 7.73 | 15.73 | 2.06 | 6.54 | yes |
| item | item export md5sum | 5.27 | 14.67 | 2.78 | 7.52 | 19.98 | 2.06 | 6.54 | yes |
| mod | mod export fixture | 9.12 | 10.12 | 1.11 | 7.30 | 15.13 | 2.06 | 6.54 | yes |
| mod | mod export lua | 8.50 | 9.74 | 1.15 | 7.60 | 15.07 | 2.06 | 6.54 | yes |
| passive | passive export fixture | 9.98 | 13.84 | 1.39 | 7.80 | 15.32 | 2.06 | 6.54 | yes |
| passive | passive export png alias+brotli | 15.17 | 17.23 | 1.14 | 14.10 | 21.89 | 2.06 | 6.54 | yes |
| mastery | mastery export fixture | 6.15 | 8.35 | 1.36 | 7.40 | 14.57 | 2.06 | 6.54 | yes |
| mastery | mastery export png alias+brotli | 9.61 | 12.78 | 1.33 | 14.25 | 21.79 | 2.06 | 6.54 | yes |
| ascendancy | ascendancy export | 2.75 | 7.23 | 2.63 | 6.89 | 14.57 | 2.06 | 6.54 | yes |
| area | area export | 6.34 | 8.66 | 1.37 | 7.44 | 14.39 | 2.06 | 6.54 | yes |
| monster | monster export | 5.77 | 8.92 | 1.55 | 7.49 | 14.20 | 2.06 | 6.54 | yes |
| map | map export series | 1.77 | 5.30 | 2.99 | 5.90 | 12.26 | 2.06 | 6.54 | yes |
| module | module export tags | 4.37 | 6.08 | 1.39 | 7.46 | 14.27 | 2.06 | 6.54 | yes |
| batch | batch export fixture | 46.53 | 72.42 | 1.56 | 11.21 | 15.59 | 2.06 | 6.54 | yes |
| gem | gem find | 3.06 | 7.19 | 2.35 | 7.54 | 14.31 | 2.06 | 6.54 | yes |
| gem | gem check | 4.61 | 7.19 | 1.56 | 7.69 | 15.40 | 2.06 | 6.54 | yes |
| gem | gem export projection | 4.01 | 7.10 | 1.77 | 7.67 | 15.50 | 2.06 | 6.54 | yes |
| gem | gem inspect | 4.59 | 7.87 | 1.71 | 7.75 | 16.67 | 2.06 | 6.54 | yes |
| gem | gem package | 5.26 | 9.72 | 1.85 | 8.38 | 16.01 | 2.06 | 6.54 | yes |
| wiki | wiki compare native error | 1.77 | 6.07 | 3.43 | 5.85 | 10.97 | 2.06 | 6.54 | yes |
| wiki | wiki audit native error | 2.29 | 6.21 | 2.71 | 5.93 | 11.11 | 2.06 | 6.54 | yes |
| cli | reject repeated option | 1.82 | 6.24 | 3.42 | 5.34 | 11.25 | 2.06 | 6.54 | yes |
| route help | route help: start | 1.69 | 5.86 | 3.47 | 5.90 | 11.72 | 2.06 | 6.54 | yes |
| route help | route help: tui table | 1.70 | 5.31 | 3.12 | 5.61 | 12.02 | 2.06 | 6.54 | yes |
| route help | route help: config show | 2.21 | 6.14 | 2.78 | 5.88 | 11.75 | 2.06 | 6.54 | yes |
| route help | route help: config get | 1.81 | 7.42 | 4.10 | 5.50 | 11.89 | 2.06 | 6.54 | yes |
| route help | route help: config set | 2.10 | 5.92 | 2.82 | 5.82 | 11.67 | 2.06 | 6.54 | yes |
| route help | route help: config unset | 1.68 | 7.03 | 4.19 | 5.84 | 11.92 | 2.06 | 6.54 | yes |
| route help | route help: unique find | 1.79 | 6.03 | 3.36 | 5.93 | 11.98 | 2.06 | 6.54 | yes |
| route help | route help: unique export | 2.14 | 6.92 | 3.23 | 5.90 | 11.71 | 2.06 | 6.54 | yes |
| route help | route help: item find | 1.94 | 5.77 | 2.97 | 5.66 | 11.32 | 2.06 | 6.54 | yes |
| route help | route help: item export | 1.73 | 5.57 | 3.22 | 5.77 | 11.61 | 2.06 | 6.54 | yes |
| route help | route help: mod export | 1.83 | 7.10 | 3.88 | 5.89 | 11.87 | 2.06 | 6.54 | yes |
| route help | route help: passive export | 2.11 | 7.13 | 3.37 | 5.80 | 11.85 | 2.06 | 6.54 | yes |
| route help | route help: area export | 2.17 | 5.99 | 2.76 | 5.49 | 11.80 | 2.06 | 6.54 | yes |
| route help | route help: ascendancy export | 2.24 | 6.00 | 2.68 | 5.98 | 11.45 | 2.06 | 6.54 | yes |
| route help | route help: skill export | 1.79 | 6.19 | 3.46 | 5.49 | 11.86 | 2.06 | 6.54 | yes |
| route help | route help: monster export | 1.80 | 6.43 | 3.58 | 5.80 | 11.61 | 2.06 | 6.54 | yes |
| route help | route help: mastery export | 1.74 | 6.88 | 3.96 | 5.81 | 11.88 | 2.06 | 6.54 | yes |
| route help | route help: incursion export | 2.29 | 7.58 | 3.31 | 5.82 | 12.83 | 2.06 | 6.54 | yes |
| route help | route help: table find | 2.38 | 7.61 | 3.20 | 5.68 | 11.95 | 2.06 | 6.54 | yes |
| route help | route help: table export | 1.64 | 7.63 | 4.66 | 5.55 | 11.98 | 2.06 | 6.54 | yes |
| route help | route help: table catalog | 2.55 | 6.18 | 2.42 | 5.92 | 11.88 | 2.06 | 6.54 | yes |
| route help | route help: map export | 1.94 | 6.34 | 3.27 | 5.91 | 11.62 | 2.06 | 6.54 | yes |
| route help | route help: module export | 1.93 | 6.03 | 3.12 | 5.96 | 12.00 | 2.06 | 6.54 | yes |
| route help | route help: batch export | 1.90 | 5.75 | 3.03 | 5.66 | 12.80 | 2.06 | 6.54 | yes |
| route help | route help: gem find | 1.66 | 6.17 | 3.72 | 5.83 | 12.10 | 2.06 | 6.54 | yes |
| route help | route help: gem check | 2.44 | 7.03 | 2.88 | 5.84 | 11.89 | 2.06 | 6.54 | yes |
| route help | route help: gem inspect | 1.70 | 5.95 | 3.50 | 5.92 | 11.95 | 2.06 | 6.54 | yes |
| route help | route help: gem export | 1.72 | 5.66 | 3.28 | 5.90 | 12.03 | 2.06 | 6.54 | yes |
| route help | route help: gem package | 1.81 | 5.26 | 2.91 | 5.92 | 12.92 | 2.06 | 6.54 | yes |
| route help | route help: build download | 1.77 | 5.47 | 3.10 | 5.71 | 11.67 | 2.06 | 6.54 | yes |
| route help | route help: build verify | 1.68 | 5.87 | 3.50 | 5.92 | 11.89 | 2.06 | 6.54 | yes |
| route help | route help: schema generate | 1.98 | 6.23 | 3.14 | 5.87 | 11.86 | 2.06 | 6.54 | yes |
| route help | route help: wiki compare | 1.92 | 7.24 | 3.77 | 5.97 | 11.44 | 2.06 | 6.54 | yes |
| route help | route help: wiki review | 2.45 | 5.98 | 2.45 | 5.89 | 11.75 | 2.06 | 6.54 | yes |
| route help | route help: wiki publish | 1.98 | 7.20 | 3.64 | 5.84 | 11.92 | 2.06 | 6.54 | yes |
| route help | route help: wiki verify | 1.78 | 7.05 | 3.97 | 5.86 | 11.72 | 2.06 | 6.54 | yes |
| route help | route help: wiki login | 2.86 | 7.32 | 2.56 | 5.77 | 11.96 | 2.06 | 6.54 | yes |
| route help | route help: wiki audit | 2.44 | 7.33 | 3.01 | 5.83 | 12.02 | 2.06 | 6.54 | yes |
| route help | route help: site export | 2.22 | 7.12 | 3.21 | 5.83 | 11.82 | 2.06 | 6.54 | yes |
| real | real poe1 table export virtual-fields | 91.17 | 90.83 | 1.00 | 28.00 | 25.84 | 2.06 | 6.54 | yes |
| real | real poe1 table export objects compact ascii | 85.14 | 86.72 | 1.02 | 26.64 | 26.64 | 2.06 | 6.54 | yes |
| real | real poe1 item export Fireball | 1698.52 | 324.84 | 0.19 | 182.17 | 124.17 | 2.06 | 6.54 | yes |
| real | real poe1 mod export Strength1 | 5008.66 | 307.84 | 0.06 | 208.93 | 157.99 | 2.06 | 6.54 | yes |
| real | real poe1 passive export lava_lash1 | 6288.71 | 428.88 | 0.07 | 170.75 | 88.86 | 2.06 | 6.54 | yes |
| real | real poe2 table catalog | 17005.33 | 4243.20 | 0.25 | 221.83 | 469.50 | 2.06 | 6.54 | yes |
| real | real poe2 mod export Strength1 | 5251.20 | 387.19 | 0.07 | 181.39 | 117.23 | 2.06 | 6.54 | yes |
| real | real poe2 passive export attributes1 | 7713.26 | 530.69 | 0.07 | 173.68 | 99.98 | 2.06 | 6.54 | yes |
| real | real poe2 gem find Fire | 195.45 | 79.30 | 0.41 | 28.52 | 26.89 | 2.06 | 6.54 | yes |
| real | real poe2 gem inspect Fireball | 4905.13 | 709.57 | 0.14 | 200.91 | 230.94 | 2.06 | 6.54 | yes |
| cli | completion bash | 2.08 | 5.99 | 2.88 | 26.89 | 26.89 | 2.06 | 6.54 | yes |
| cli | completion zsh | 2.28 | 6.39 | 2.80 | 26.89 | 26.89 | 2.06 | 6.54 | yes |
| cli | completion fish | 2.20 | 7.12 | 3.23 | 26.89 | 26.89 | 2.06 | 6.54 | yes |
| cli | completion powershell | 2.23 | 6.75 | 3.03 | 26.89 | 26.89 | 2.06 | 6.54 | yes |

Timed equal-output cases: **107**.

### Verdict

Blood is faster in **97/107** equal-output cases and Goose is faster in **10/107**.
The median Goose/Blood ratio is **2.71x** and the geometric mean is **1.89x**;
excluding startup-dominated `route help` cases the geometric mean is **1.38x**.
Sub-1.00 cases in this run (1.00x entries are parity within measurement noise): table export fixture default (1.00x), real poe1 table export virtual-fields (1.00x), real poe1 item export Fireball (0.19x), real poe1 mod export Strength1 (0.06x), real poe1 passive export lava_lash1 (0.07x), real poe2 table catalog (0.25x), real poe2 mod export Strength1 (0.07x), real poe2 passive export attributes1 (0.07x), real poe2 gem find Fire (0.41x), real poe2 gem inspect Fireball (0.14x).

Biggest Blood wins: route help: table export (4.66x), route help: config unset (4.19x), table export real output dir (4.16x).
Biggest Goose wins: real poe1 mod export Strength1 (0.06x), real poe1 passive export lava_lash1 (0.07x), real poe2 passive export attributes1 (0.07x).

### Historical optimization results: before and after

This table preserves an earlier baseline of cases that were slower before the
table-layout/entry-cache/direct-write changes; current per-case results above
are authoritative. The changes cache decoded tables per command, scan
catalogue/schema rows without per-line string copies, cache gem schema layouts,
and write staged batch pages without a synced per-file write. Output hashes
stayed equal for every case.

| Case | Before Blood ms | Before Goose ms | Before G/B | After Blood ms | After Goose ms | After G/B |
|---|---:|---:|---:|---:|---:|---:|
| batch export fixture | 1016.79 | 64.33 | 0.06 | 46.53 | 72.42 | 1.56 |
| table catalog | 67.82 | 13.09 | 0.19 | 10.95 | 13.02 | 1.19 |
| area export | 33.31 | 7.93 | 0.24 | 6.34 | 8.66 | 1.37 |
| gem export projection | 25.39 | 7.26 | 0.29 | 4.01 | 7.10 | 1.77 |
| gem check | 24.97 | 7.19 | 0.29 | 4.61 | 7.19 | 1.56 |
| gem inspect | 26.68 | 8.28 | 0.31 | 4.59 | 7.87 | 1.71 |
| gem package | 28.82 | 9.19 | 0.32 | 5.26 | 9.72 | 1.85 |
| monster export | 24.66 | 7.58 | 0.31 | 5.77 | 8.92 | 1.55 |
| mod export lua | 18.26 | 9.64 | 0.53 | 8.50 | 9.74 | 1.15 |
| mod export fixture | 18.66 | 10.16 | 0.54 | 9.12 | 10.12 | 1.11 |
| passive export png alias+brotli | 20.29 | 16.29 | 0.80 | 15.17 | 17.23 | 1.14 |
| passive export fixture | 15.39 | 13.10 | 0.85 | 9.98 | 13.84 | 1.39 |

Earlier best-of-9/11 checks measured area export 5.57 ms Blood vs 8.50 ms Goose (1.53x), table catalog 13.44 ms vs 12.93 ms (0.96x) and table export real parquet 14.32 ms vs 15.95 ms (1.11x).
Speed-gap closure on the five target cases: `config get language` (3.34x faster than Goose), `unique find` (1.51x faster), `table export real virtual-fields` (1.00x, parity), `table export real objects+compact+ascii` (1.29x faster), and `table catalog` (1.19x faster). For `unique find`, Blood keeps one `std.json` grammar: the optimized zero-copy `std.json.Cursor` loader and pre-folded alias arrays closed the gap; a second fast JSON scanner was rejected because it duplicated grammar for about 5 ms. Real-fleet rows sit next to the fixture rows in this table; those bundles are byte-identical but many are Goose-faster because Goose embeds or caches bundle data that Blood re-reads per table. Other sub-1.0 rows are small absolute differences. No new real-fleet row was closed in round 10: `table export real virtual-fields` moved from 0.96x to 1.00x parity. The remaining Goose-faster real-fleet rows and RSS losers are accepted for this round; closing them needs one shared parsed bundle index/schema cache across table loads, beyond the production-line budget.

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
| Production lines | 53543 | 50907 | 1.05x |
| Production tokens | 613347 | 823385 | 0.74x |
| Test files | 187 | 148 | 1.26x |
| Test lines | 16314 | 14245 | 1.14x |

## Build, check, test and lint

| Metric | Blood | Goose | Ratio / note |
|---|---:|---:|---|
| release build (both compiler caches cold) | 22.74 s | 183.50 s | G/B 8.07x; Blood: ok (rc 0); Goose: ok (rc 0) |
| check (both compiler caches cold) | 2.54 s | 18.02 s | G/B 7.08x; Blood: ok (rc 0); Goose: ok (rc 0); main package + format check; full 148-suite make check sweep not measured |
| test suite (both compiler caches cold) | 31.58 s | 291.63 s | G/B 9.24x; Blood: ok listed=0 picked=678 executed=678 passed=678 failed=0 skipped=0 refused=0; Goose: bounded runner wall time 291.63 s; 122 passed, 8 timed out at 20.0 s per-suite bound, 18 failed; sum of per-suite times 1142.02 s (148/148 suites attempted; see .cache/benchmark/goose_suites.json) |
| lint (both compiler caches cold) | 2.86 s | 11.90 s | G/B 4.17x; Blood: ok: 0 lint findings; Goose: ok (rc 0); linter build + lint run |

Command notes from the systems run:

Every row clears both compiler caches first: Blood removes `~/.cache/blood/objs`, `~/.cache/blood/v1/ws` and `plan.key`; Goose removes `.cache/goose/home/build`, `.cache/goose/xdg` and `.cache/goose/tmp`. Goose test times are the bounded per-suite Blood runner wall time (`tools/blood/goose-suite-times.blood`), because one whole-suite command exceeds the 1200 s systems bound; the row note also gives the per-suite sum and passed/timed-out/failed counts.

- **build**: Blood `rm -f blood/pypoe_blood; cd blood && ../tools/blood/blood build --release`; Goose `rm -rf .cache/goose/home/build .cache/goose/pypoe; tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`.
- **check**: Blood `cd blood && ../tools/blood/blood check --all-errors`; Goose `tools/goose-toolchain/goose check goose/main.goose --offline; tools/goose-toolchain/goose format --check goose tools/analysis`.
- **test**: Blood `cd blood && ../tools/blood/blood test`; Goose `tools/blood/blood run blood_tools.goose_suite_times.main -- --timeout 20 --jobs 4`.
- **lint**: Blood `cd blood && ../tools/blood/blood lint --format=compact`; Goose `tools/goose-toolchain/goose build tools/vendor/goose-lint/main.goose --offline -o .cache/goose/goose-lint; .cache/goose/goose-lint --deny-warnings goose`.

Raw results are in `.cache/benchmark/results.json` and `.cache/benchmark/systems.json`.

