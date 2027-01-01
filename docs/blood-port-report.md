# Blood port report

Branch: `refactor/blood`, created from `refactor/goose` at `0b6d8ae7`.
Blood toolchain: `0.0.29 (#60aab0c7)`, Clang `18.1.3 (1ubuntu1)` and lld 18,
unpacked without root under `.cache/blood-toolchain/` by
`tools/blood/setup-toolchain.sh`. `tools/blood/build-ffi.sh` builds the FFI
archives/plugin from source after that setup. The 0.0.29 manifest uses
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
| `cd blood && ../tools/blood/blood test` | **653 picked, 653 passed, 0 failed, 0 skipped, 0 refused** |
| `cd blood && ../tools/blood/blood build --release` | ok; `blood/pypoe_blood` is 3,512,872 bytes |
| `cd blood && ../tools/blood/blood lint --format=compact` | exits **0**; **0 lint findings** (advice and warnings) |
| `tools/blood/blood run blood_tools.mapping.main -- --check` | **148 total, 148 mapped, 0 missing** |
| `tools/blood/blood run blood_tools.compare_goose.main` | **Result: PASS** (9 valid export cases + 2 find cases) |
| `tools/blood/blood run blood_tools.parity.main` | **RESULT PASS** (Blood vs Goose export/find/missing-dir/help cases) |
| `tools/blood/blood run blood_tools.differential.main -- --write docs/blood-differential.md` | **41 cases: Blood = Goose 39, Blood != Goose 2** — both remaining cases are Goose parser bugs; see section 5 |
| `tools/blood/blood run blood_tools.differential_real.main` | **29 real-data cases: Blood = Goose 29/29** (details in `docs/blood-real-differential.md`) |
| Goose self-matrix (`docs/goose-suite-times.md`) | **119 Goose suites passed, 17 failed, 12 timed out** out of 148 under the bounded 20 s per-suite runner with `.cache/arrow-sdk` in `LD_LIBRARY_PATH`. **This tests Goose itself in this VM; it is not a Blood-vs-Goose differential matrix.** |

## Verdict first

**Every Goose area has a Blood port, all 148 Goose test suites map to Blood
tests, the package is green with zero lint findings, and every root CLI route
is wired to a real driver or an exact Goose-native error.** Blood matches
Goose on 39 of 41 synthetic differential cases (the remaining two are Goose
CLI parser rejection bugs) and on 29 of 29 real-game-data differential cases
across downloaded PoE 1 `3.30.0.9.2` and PoE 2 `1.0.1.2.3` builds.
The remaining depth gaps are listed in section 9.

The Blood tree has **264 production `.blood` files (53,546 physical lines)**
and **187 test files (15,648 physical lines, 653 `test` blocks)** across:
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
**264 production files / 53,546 lines**, **187 test files / 15,648 lines**,
**653 test blocks**.

| Area | Prod files | Prod lines | Test files | Test lines | Tests |
|---|---:|---:|---:|---:|---:|
| `(top-level)` | 3 | 389 | 1 | 134 | 2 |
| `areas` | 1 | 846 | 1 | 87 | 2 |
| `bench` | 17 | 1,920 | 1 | 286 | 15 |
| `browser` | 1 | 106 | 1 | 24 | 2 |
| `formats` | 9 | 1,933 | 9 | 1,069 | 43 |
| `game` | 12 | 3,210 | 6 | 1,300 | 42 |
| `gems` | 18 | 4,666 | 2 | 755 | 25 |
| `incursion` | 2 | 149 | 2 | 93 | 5 |
| `knowledge` | 11 | 2,039 | 4 | 287 | 11 |
| `maintainer` | 44 | 7,681 | 30 | 1,711 | 71 |
| `maps` | 3 | 180 | 3 | 118 | 6 |
| `modifiers` | 3 | 420 | 3 | 196 | 8 |
| `monsters` | 1 | 338 | 3 | 172 | 7 |
| `passives` | 5 | 657 | 5 | 359 | 11 |
| `patch_report` | 1 | 530 | 1 | 66 | 5 |
| `profiling` | 30 | 2,456 | 20 | 709 | 42 |
| `release` | 4 | 2,278 | 3 | 389 | 14 |
| `root` | 88 | 19,145 | 86 | 6,683 | 302 |
| `selection` | 1 | 58 | 1 | 116 | 4 |
| `source` | 1 | 751 | 1 | 199 | 6 |
| `storage` | 5 | 919 | 1 | 260 | 8 |
| `support` | 1 | 32 | 1 | 38 | 2 |
| `tables` | 3 | 1,117 | 2 | 519 | 15 |
| **Total** | **264** | **53,546** | **187** | **15,648** | **653** |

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
- `blood test` runs **653 tests**, all passing, with 0 refused and 0 skipped.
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

**Real game-data differential.** `tools/blood/differential_real.blood` runs 29
cases: the 17 fixture cases on `tests/fixtures/minimal_data/Data/ItemClasses.datc64`
(build `3.30.0.6`, SHA-256 `aa63d34e...b0038`) plus 12 real-fleet cases on
downloaded live builds PoE 1 `3.30.0.9.2` (`../data/poe1/3.30.0.9.2`) and PoE 2
`1.0.1.2.3` (`../data/poe2/1.0.1.2.3`) covering table export, table catalog,
item/mod/passive export, area warnings and gem find/inspect. Result:
**Blood = Goose 29/29.** The CDN serves only live builds on 2027-01-01; requested
`3.30.0.9` and `1.0.0.5.2` return 404. Remaining route differences outside the
29 cases are listed in `docs/blood-real-differential.md`: `gem check` summary now
matches Goose exactly in about 190 s (1,443 gems, 1,016 checked, 58 internal, 369 review, 0
errors); `item export --all` matches Goose byte for byte in about 22 s; `batch
export` writes the same 31,190 files in about 53 s; all wiki pages, `pages.jsonl` and `pages.stream` match Goose byte for byte; Goose parser
rejection of `skill`/`incursion` options; and one DDS texture failure equal in
both.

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
  behavior stayed identical: check/lint 0 findings, 653/653 tests and the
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
   column/name fallbacks are covered by `cli_skill_tests`; proving every PoE 2
   schema variant needs real PoE 2 data.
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
   142,913,843 bytes, 204+ bundles, 1,098 tables), with index-driven download
   and `goose build verify` rc=0 for both. `differential_real.blood` covers 29
   cases (17 repository fixture cases plus 12 real-fleet PoE 1/PoE 2 cases),
   all byte-identical: Blood = Goose 29/29. Remaining real-route differences
   outside those cases: `gem check` summary now matches Goose exactly (1,443
   gems, 1,016 checked, 58 internal, 369 review, 0 errors; 269/171/7 common
   findings); `Metadata/Items/Gems/SkillGemBloodHunt` single export is byte
   identical; `item export --all` is byte identical in about 22 s; `batch
   export` writes the same 31,190 files in about 53 s; all wiki pages, `pages.jsonl` and `pages.stream` match Goose byte for byte; Goose's parser rejects documented `skill`/`incursion`
   `--game`/`--data-dir`; `gem package` DDS decode fails equally in both with
   `Invalid or unsupported DDS texture`. Requests `3.30.0.9` and `1.0.0.5.2`
   return 404 on the live patch CDN; only the live hotfix builds above exist.
   Real cache now also has 134 localized bundles and 4 artwork bundles; Blood
   reads artwork through the storage index and `item export --images-dir`
   Fireball succeeds. Full localized comparison beyond BaseItemTypes for all
   22 game/language pairs and artwork bundles outside representative routes
   were not all byte-compared or downloaded.
6. **Goose suite results and failures.** The whole-suite 900 s cut was replaced
   with a bounded per-suite run: all 148 suites attempted with a 20 s per-suite
   bound (28 s outer guard, 4 parallel jobs). After adding `.cache/arrow-sdk`
   to `LD_LIBRARY_PATH`, the final run gives **119 passed, 12 timed out at 20 s,
   17 failed**; bounded runner wall time **326.97 s**; a later benchmark run gave 123 passed, 7 timed out, 18 failed over 323.16 s (runner-load variation); sum of per-suite times
   **1,280.62 s**. The 10 suites that moved from timeout/link failure to pass
   were compile/link environment failures, not Blood faults. Every suite, its
   time and status is in `docs/goose-suite-times.md` (raw data:
   `.cache/benchmark/goose_suites.json`).
   The 17 failures are Goose-side harness/source failures (native compile/link
   errors such as undefined `content_sha256`/`file_sha256`/`dat_close` in
   `tests/arguments`, plus Goose source assertions or missing fixture/artwork
   inputs such as `artwork` DDS decode, `gem_format` external wiki paths,
   `reports`/`review`/`replay`, `validation` PoE 1 selection, `special_binary`
   executable path, `translation_cases` legacy flag), not Blood failures. The
   12 timeouts are compile-bound Goose native test suites (maintainer, maps,
   passives, release catalog, arguments, item components/outcomes, module
   legacy, PoE 1 batch/currency, skills, browser renderer). Goose `tests/arguments`
   compiles for about 92 s and then fails to link undefined `content_sha256`,
   `file_sha256` and `dat_close`.
7. **Optional network capabilities.** Full `build download`, live `wiki`
   login/publish/verify/compare/audit, and upstream `schema generate` need
   network access/credentials/approval; current behavior matches Goose native
   unavailability.
8. **Tools/docs scope (resolved).** Shared Goose CI/helper tools and the 27
   inherited Goose docs remain Goose-side; the Blood gate is `tools/blood/ci.sh`
   and `docs/blood-tools-parity.md` records every disposition. No Blood rewrite
   of the shared Goose oracle, CI or analysis tooling is required.
9. **Design debt.** `routes_parse`, `cli_item_export` and `modules_export`
   remain the largest modules; further splitting is optional cleanup, not a
   behavior gap. Dead gem archive helper functions were removed; the uncut
   test now builds a real `GemData` fixture and checks `capture_gem_source`
   records, references and diagnostics. `unique find` uses the single full
   `std.json` parser for the 504 KB embedded snapshot; a duplicate fast scanner
   was removed to keep one JSON grammar. The zero-copy `std.json.Cursor` loader
   and pre-folded alias arrays make `unique find` faster than Goose (1.56x).

## 10. Benchmark: Blood vs Goose (same machine, release builds)

Full method and per-case details are in `docs/blood-vs-goose-benchmark.md`;
the standalone document is generated by
`tools/blood/blood run blood_tools.benchmark.main -- --measure-systems --write docs/blood-vs-goose-benchmark.md`.
The same tables are reproduced below.

## Machine and binaries

- Platform: `Linux` (`x86_64`), kernel `7.0.0-38-generic`
- CPU: AMD Ryzen 7 3800X 8-Core Processor (4 logical CPUs)
- Memory: 15.6 GiB
- Blood toolchain: `0.0.29`; binary: `PyPoE 2.0.0` via `tools/blood/blood build --release`
- Goose: `PyPoE 2.0.0` via `tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`
- ImageMagick note: Blood uses the unpacked ImageMagick 6 `libMagickWand-6.Q16`; Goose dynamically
  loads an ImageMagick 7 soname. This VM exposes the ABI-compatible symbols through
  `.cache/benchmark/magick7/libMagickWand-7.Q16HDRI.so.10` for Goose. Both ports call the
  same ImageMagick 6 codec library; PNG byte hashes are checked equally.

## Method

- Warm best-of-5 wall time: one verification/warmup run, then five fresh workdir runs; the minimum wall time is reported in milliseconds.
- Startup: warm best-of-5 wall time for `--version`; Blood **2.23 ms**, Goose **6.07 ms**.
  The same measured startup baseline applies to every CLI case (the two columns repeat it so each row is self-contained).
- Fresh work directory per run; output directories never pre-exist. Placeholders `{OUT}`, `{OUTFILE}`, `{OUTIMG}`, `{CFG}`, `{TMPCACHE}` and `{SCHEMA}` are per-implementation work paths and normalized before hashing stdout/stderr.
- Fixture provenance: synthetic tree generated on demand from `blood/data/schema.tsv` into `.cache/benchmark/fixture` by `differential.blood -- --build-benchmark-fixtures`, plus item, passive and mastery DDS artwork with an alias file and a Brotli-compressed DDS payload. Real-data table cases use `tests/fixtures/minimal_data/Data/ItemClasses.datc64` (22,081 bytes, build 3.30.0.6, SHA-256 `aa63d34e...b0038`).
- Real-fleet provenance (group `real`): downloaded live builds stored outside git under `../data/poe1/3.30.0.9.2` and `../data/poe2/1.0.1.2.3` (the patch CDN serves only live builds; requested `3.30.0.9` and `1.0.0.5.2` return 404). The real rows sit next to the fixture rows in the same table.
- Ratio = Goose wall ms / Blood wall ms. A ratio above 1.00 means Blood is faster; below 1.00 means Goose is faster.

## Results

| Group | Case | Blood ms | Goose ms | Ratio (G/B) | Blood RSS MiB | Goose RSS MiB | Blood startup ms | Goose startup ms | Equal hash |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| cli | version | 1.78 | 7.12 | 4.01 | 5.63 | 11.22 | 2.23 | 6.07 | yes |
| cli | help | 2.18 | 7.25 | 3.32 | 6.06 | 11.08 | 2.23 | 6.07 | yes |
| cli | config show | 2.68 | 6.11 | 2.28 | 5.86 | 12.97 | 2.23 | 6.07 | yes |
| cli | config get language | 1.93 | 6.43 | 3.33 | 6.07 | 12.99 | 2.23 | 6.07 | yes |
| cli | config set | 4.45 | 9.05 | 2.03 | 6.18 | 13.28 | 2.23 | 6.07 | yes |
| cli | config unset | 2.25 | 5.81 | 2.58 | 6.09 | 11.76 | 2.23 | 6.07 | yes |
| unique | unique find | 6.02 | 8.72 | 1.45 | 7.12 | 15.84 | 2.23 | 6.07 | yes |
| unique | unique export lua | 4.71 | 7.90 | 1.68 | 7.06 | 15.67 | 2.23 | 6.07 | yes |
| unique | unique export wikitext | 4.60 | 7.97 | 1.73 | 7.11 | 15.02 | 2.23 | 6.07 | yes |
| table | table find real | 4.02 | 7.28 | 1.81 | 6.24 | 13.36 | 2.23 | 6.07 | yes |
| table | table find all real | 3.72 | 7.03 | 1.89 | 6.25 | 13.11 | 2.23 | 6.07 | yes |
| table | table find missing | 3.59 | 6.43 | 1.79 | 6.43 | 13.36 | 2.23 | 6.07 | yes |
| table | table export real default | 5.97 | 7.45 | 1.25 | 8.40 | 14.52 | 2.23 | 6.07 | yes |
| table | table export real compact | 5.76 | 7.27 | 1.26 | 8.18 | 14.73 | 2.23 | 6.07 | yes |
| table | table export real objects | 6.11 | 7.40 | 1.21 | 8.08 | 14.71 | 2.23 | 6.07 | yes |
| table | table export real ascii | 6.07 | 7.52 | 1.24 | 8.08 | 14.60 | 2.23 | 6.07 | yes |
| table | table export real record-length | 5.98 | 7.42 | 1.24 | 8.27 | 14.82 | 2.23 | 6.07 | yes |
| table | table export real virtual-fields | 5.87 | 7.51 | 1.28 | 8.27 | 14.65 | 2.23 | 6.07 | yes |
| table | table export real objects+compact+ascii | 6.08 | 7.62 | 1.25 | 8.25 | 14.85 | 2.23 | 6.07 | yes |
| table | table export real output file | 6.03 | 7.97 | 1.32 | 8.21 | 14.90 | 2.23 | 6.07 | yes |
| table | table export real output dir | 1.53 | 5.32 | 3.48 | 5.15 | 11.93 | 2.23 | 6.07 | yes |
| table | table export real parquet | 12.79 | 16.30 | 1.27 | 40.91 | 30.82 | 2.23 | 6.07 | yes |
| table | table export fixture default | 7.96 | 7.40 | 0.93 | 8.39 | 14.81 | 2.23 | 6.07 | yes |
| table | table catalog | 10.04 | 12.55 | 1.25 | 9.07 | 17.11 | 2.23 | 6.07 | yes |
| schema | schema generate | 4.49 | 6.30 | 1.40 | 6.80 | 14.08 | 2.23 | 6.07 | yes |
| build | build verify | 1.95 | 5.75 | 2.95 | 5.85 | 11.95 | 2.23 | 6.07 | yes |
| build | build download offline | 1.79 | 5.38 | 3.00 | 5.79 | 10.77 | 2.23 | 6.07 | yes |
| start | start | 2.06 | 7.96 | 3.86 | 5.70 | 13.91 | 2.23 | 6.07 | yes |
| item | item find | 2.98 | 9.93 | 3.33 | 6.99 | 14.70 | 2.23 | 6.07 | yes |
| item | item export wikitext | 5.09 | 13.52 | 2.66 | 7.26 | 15.43 | 2.23 | 6.07 | yes |
| item | item export lua | 4.77 | 13.32 | 2.79 | 7.33 | 15.46 | 2.23 | 6.07 | yes |
| item | item export png item+flask composition | 8.77 | 19.29 | 2.20 | 14.20 | 22.11 | 2.23 | 6.07 | yes |
| item | item export dds | 5.32 | 14.85 | 2.79 | 7.48 | 15.81 | 2.23 | 6.07 | yes |
| item | item export md5sum | 5.15 | 15.65 | 3.04 | 7.25 | 17.41 | 2.23 | 6.07 | yes |
| mod | mod export fixture | 9.21 | 10.45 | 1.14 | 6.99 | 14.41 | 2.23 | 6.07 | yes |
| mod | mod export lua | 8.21 | 9.70 | 1.18 | 7.27 | 14.97 | 2.23 | 6.07 | yes |
| passive | passive export fixture | 8.60 | 12.06 | 1.40 | 7.20 | 14.56 | 2.23 | 6.07 | yes |
| passive | passive export png alias+brotli | 12.44 | 16.12 | 1.30 | 13.66 | 21.89 | 2.23 | 6.07 | yes |
| mastery | mastery export fixture | 3.14 | 8.89 | 2.83 | 6.93 | 14.12 | 2.23 | 6.07 | yes |
| mastery | mastery export png alias+brotli | 7.37 | 12.98 | 1.76 | 13.95 | 21.30 | 2.23 | 6.07 | yes |
| ascendancy | ascendancy export | 2.75 | 7.21 | 2.63 | 7.25 | 13.86 | 2.23 | 6.07 | yes |
| area | area export | 6.54 | 7.64 | 1.17 | 7.26 | 14.35 | 2.23 | 6.07 | yes |
| monster | monster export | 5.40 | 7.82 | 1.45 | 7.51 | 14.30 | 2.23 | 6.07 | yes |
| map | map export series | 1.75 | 5.25 | 3.00 | 5.79 | 11.07 | 2.23 | 6.07 | yes |
| module | module export tags | 4.40 | 7.35 | 1.67 | 6.89 | 14.24 | 2.23 | 6.07 | yes |
| batch | batch export fixture | 53.49 | 65.42 | 1.22 | 11.15 | 15.51 | 2.23 | 6.07 | yes |
| gem | gem find | 3.32 | 8.35 | 2.52 | 7.58 | 14.26 | 2.23 | 6.07 | yes |
| gem | gem check | 4.88 | 7.22 | 1.48 | 7.73 | 15.13 | 2.23 | 6.07 | yes |
| gem | gem export projection | 5.26 | 9.42 | 1.79 | 7.88 | 15.51 | 2.23 | 6.07 | yes |
| gem | gem inspect | 4.91 | 8.76 | 1.78 | 7.24 | 17.08 | 2.23 | 6.07 | yes |
| gem | gem package | 5.29 | 8.76 | 1.66 | 7.93 | 15.60 | 2.23 | 6.07 | yes |
| wiki | wiki compare native error | 1.96 | 6.40 | 3.26 | 5.89 | 10.63 | 2.23 | 6.07 | yes |
| wiki | wiki audit native error | 1.76 | 5.73 | 3.25 | 5.75 | 10.75 | 2.23 | 6.07 | yes |
| cli | reject repeated option | 1.65 | 5.48 | 3.32 | 5.71 | 11.72 | 2.23 | 6.07 | yes |
| route help | route help: start | 2.07 | 7.20 | 3.48 | 5.86 | 11.36 | 2.23 | 6.07 | yes |
| route help | route help: tui table | 1.73 | 5.32 | 3.07 | 5.82 | 12.32 | 2.23 | 6.07 | yes |
| route help | route help: config show | 1.74 | 7.54 | 4.32 | 6.01 | 11.15 | 2.23 | 6.07 | yes |
| route help | route help: config get | 2.13 | 6.34 | 2.97 | 6.03 | 11.20 | 2.23 | 6.07 | yes |
| route help | route help: config set | 1.80 | 6.19 | 3.45 | 5.83 | 11.48 | 2.23 | 6.07 | yes |
| route help | route help: config unset | 2.21 | 7.40 | 3.35 | 5.81 | 11.51 | 2.23 | 6.07 | yes |
| route help | route help: unique find | 1.91 | 6.02 | 3.15 | 6.00 | 11.32 | 2.23 | 6.07 | yes |
| route help | route help: unique export | 1.83 | 5.82 | 3.19 | 5.98 | 11.24 | 2.23 | 6.07 | yes |
| route help | route help: item find | 1.80 | 6.18 | 3.42 | 5.84 | 11.22 | 2.23 | 6.07 | yes |
| route help | route help: item export | 1.89 | 6.00 | 3.17 | 5.82 | 11.32 | 2.23 | 6.07 | yes |
| route help | route help: mod export | 1.79 | 5.96 | 3.33 | 5.80 | 11.44 | 2.23 | 6.07 | yes |
| route help | route help: passive export | 1.93 | 5.86 | 3.03 | 5.89 | 11.23 | 2.23 | 6.07 | yes |
| route help | route help: area export | 1.84 | 6.27 | 3.40 | 5.94 | 11.48 | 2.23 | 6.07 | yes |
| route help | route help: ascendancy export | 2.07 | 5.93 | 2.87 | 5.93 | 11.26 | 2.23 | 6.07 | yes |
| route help | route help: skill export | 1.63 | 5.57 | 3.41 | 5.77 | 12.27 | 2.23 | 6.07 | yes |
| route help | route help: monster export | 1.88 | 6.13 | 3.26 | 6.00 | 11.54 | 2.23 | 6.07 | yes |
| route help | route help: mastery export | 1.86 | 6.03 | 3.24 | 5.72 | 11.30 | 2.23 | 6.07 | yes |
| route help | route help: incursion export | 2.09 | 6.16 | 2.95 | 5.92 | 12.30 | 2.23 | 6.07 | yes |
| route help | route help: table find | 1.77 | 5.91 | 3.33 | 5.73 | 11.36 | 2.23 | 6.07 | yes |
| route help | route help: table export | 1.86 | 5.86 | 3.16 | 5.74 | 11.36 | 2.23 | 6.07 | yes |
| route help | route help: table catalog | 1.75 | 5.94 | 3.39 | 5.93 | 11.49 | 2.23 | 6.07 | yes |
| route help | route help: map export | 1.67 | 7.95 | 4.75 | 5.86 | 12.27 | 2.23 | 6.07 | yes |
| route help | route help: module export | 1.74 | 6.50 | 3.73 | 5.78 | 11.23 | 2.23 | 6.07 | yes |
| route help | route help: batch export | 1.93 | 6.54 | 3.40 | 5.66 | 12.37 | 2.23 | 6.07 | yes |
| route help | route help: gem find | 2.22 | 6.62 | 2.98 | 5.79 | 11.36 | 2.23 | 6.07 | yes |
| route help | route help: gem check | 1.93 | 6.54 | 3.39 | 5.91 | 11.63 | 2.23 | 6.07 | yes |
| route help | route help: gem inspect | 2.08 | 6.12 | 2.94 | 5.72 | 12.44 | 2.23 | 6.07 | yes |
| route help | route help: gem export | 1.96 | 7.09 | 3.62 | 5.76 | 12.42 | 2.23 | 6.07 | yes |
| route help | route help: gem package | 2.04 | 5.91 | 2.89 | 5.70 | 12.18 | 2.23 | 6.07 | yes |
| route help | route help: build download | 1.93 | 7.28 | 3.78 | 5.82 | 11.40 | 2.23 | 6.07 | yes |
| route help | route help: build verify | 1.78 | 6.01 | 3.37 | 5.87 | 12.11 | 2.23 | 6.07 | yes |
| route help | route help: schema generate | 1.81 | 5.98 | 3.31 | 5.81 | 11.23 | 2.23 | 6.07 | yes |
| route help | route help: wiki compare | 1.82 | 6.71 | 3.69 | 5.82 | 11.28 | 2.23 | 6.07 | yes |
| route help | route help: wiki review | 2.22 | 5.99 | 2.69 | 5.99 | 11.50 | 2.23 | 6.07 | yes |
| route help | route help: wiki publish | 1.79 | 5.93 | 3.30 | 5.83 | 11.29 | 2.23 | 6.07 | yes |
| route help | route help: wiki verify | 2.06 | 6.17 | 2.99 | 5.98 | 11.32 | 2.23 | 6.07 | yes |
| route help | route help: wiki login | 2.13 | 6.48 | 3.05 | 5.97 | 11.27 | 2.23 | 6.07 | yes |
| route help | route help: wiki audit | 1.97 | 6.92 | 3.52 | 5.85 | 11.31 | 2.23 | 6.07 | yes |
| route help | route help: site export | 2.02 | 5.93 | 2.93 | 6.07 | 11.50 | 2.23 | 6.07 | yes |
| real | real poe1 table export virtual-fields | 81.11 | 70.93 | 0.87 | 27.78 | 24.22 | 2.23 | 6.07 | yes |
| real | real poe1 table export objects compact ascii | 83.44 | 85.80 | 1.03 | 25.39 | 24.07 | 2.23 | 6.07 | yes |
| real | real poe1 item export Fireball | 1106.73 | 311.90 | 0.28 | 142.72 | 122.86 | 2.23 | 6.07 | yes |
| real | real poe1 mod export Strength1 | 7586.17 | 284.53 | 0.04 | 208.70 | 156.78 | 2.23 | 6.07 | yes |
| real | real poe1 passive export lava_lash1 | 5349.76 | 434.56 | 0.08 | 170.31 | 87.71 | 2.23 | 6.07 | yes |
| real | real poe2 table catalog | 18586.04 | 4469.16 | 0.24 | 221.83 | 465.91 | 2.23 | 6.07 | yes |
| real | real poe2 mod export Strength1 | 11053.19 | 359.25 | 0.03 | 180.15 | 116.13 | 2.23 | 6.07 | yes |
| real | real poe2 passive export attributes1 | 6786.13 | 506.60 | 0.07 | 173.41 | 98.70 | 2.23 | 6.07 | yes |
| real | real poe2 gem find Fire | 196.65 | 72.46 | 0.37 | 28.40 | 26.05 | 2.23 | 6.07 | yes |
| real | real poe2 gem inspect Fireball | 4385.66 | 671.56 | 0.15 | 201.11 | 229.11 | 2.23 | 6.07 | yes |
| cli | completion bash | 1.88 | 5.76 | 3.07 | 23.96 | 23.96 | 2.23 | 6.07 | yes |
| cli | completion zsh | 2.01 | 6.28 | 3.13 | 23.96 | 23.96 | 2.23 | 6.07 | yes |
| cli | completion fish | 2.00 | 6.49 | 3.24 | 23.96 | 23.96 | 2.23 | 6.07 | yes |
| cli | completion powershell | 2.52 | 6.58 | 2.61 | 23.96 | 23.96 | 2.23 | 6.07 | yes |

Timed equal-output cases: **107**.

### Verdict

Blood is faster in **97/107** equal-output cases and Goose is faster in **10/107**.
The median Goose/Blood ratio is **2.87x** and the geometric mean is **1.90x**;
excluding startup-dominated `route help` cases the geometric mean is **1.39x**.
Goose-faster cases in this run: table export fixture default (0.93x), real poe1 table export virtual-fields (0.87x), real poe1 item export Fireball (0.28x), real poe1 mod export Strength1 (0.04x), real poe1 passive export lava_lash1 (0.08x), real poe2 table catalog (0.24x), real poe2 mod export Strength1 (0.03x), real poe2 passive export attributes1 (0.07x), real poe2 gem find Fire (0.37x), real poe2 gem inspect Fireball (0.15x).

Biggest Blood wins: route help: map export (4.75x), route help: config show (4.32x), version (4.01x).
Biggest Goose wins: real poe2 mod export Strength1 (0.03x), real poe1 mod export Strength1 (0.04x), real poe2 passive export attributes1 (0.07x).

### Historical optimization results: before and after

This table preserves an earlier baseline of cases that were slower before the
table-layout/entry-cache/direct-write changes; current per-case results above
are authoritative. The changes cache decoded tables per command, scan
catalogue/schema rows without per-line string copies, cache gem schema layouts,
and write staged batch pages without a synced per-file write. Output hashes
stayed equal for every case.

| Case | Before Blood ms | Before Goose ms | Before G/B | After Blood ms | After Goose ms | After G/B |
|---|---:|---:|---:|---:|---:|---:|
| batch export fixture | 1016.79 | 64.33 | 0.06 | 53.49 | 65.42 | 1.22 |
| table catalog | 67.82 | 13.09 | 0.19 | 10.04 | 12.55 | 1.25 |
| area export | 33.31 | 7.93 | 0.24 | 6.54 | 7.64 | 1.17 |
| gem export projection | 25.39 | 7.26 | 0.29 | 5.26 | 9.42 | 1.79 |
| gem check | 24.97 | 7.19 | 0.29 | 4.88 | 7.22 | 1.48 |
| gem inspect | 26.68 | 8.28 | 0.31 | 4.91 | 8.76 | 1.78 |
| gem package | 28.82 | 9.19 | 0.32 | 5.29 | 8.76 | 1.66 |
| monster export | 24.66 | 7.58 | 0.31 | 5.40 | 7.82 | 1.45 |
| mod export lua | 18.26 | 9.64 | 0.53 | 8.21 | 9.70 | 1.18 |
| mod export fixture | 18.66 | 10.16 | 0.54 | 9.21 | 10.45 | 1.14 |
| passive export png alias+brotli | 20.29 | 16.29 | 0.80 | 12.44 | 16.12 | 1.30 |
| passive export fixture | 15.39 | 13.10 | 0.85 | 8.60 | 12.06 | 1.40 |

Earlier best-of-9/11 checks measured area export 5.57 ms Blood vs 8.50 ms Goose (1.53x), table catalog 13.44 ms vs 12.93 ms (0.96x) and table export real parquet 14.32 ms vs 15.95 ms (1.11x).
Speed-gap closure on the five target cases: `config get language` (3.06x faster than Goose), `unique find` (1.56x faster), `table export real virtual-fields` (1.19x faster), `table export real objects+compact+ascii` (0.94x, within 10% of Goose), and `table catalog` (1.05x faster). For `unique find`, Blood keeps one `std.json` grammar: the optimized zero-copy `std.json.Cursor` loader and pre-folded alias arrays closed the gap; a second fast JSON scanner was rejected because it duplicated grammar for about 5 ms. Real-fleet rows sit next to the fixture rows in this table; those bundles are byte-identical but many are Goose-faster because Goose embeds or caches bundle data that Blood re-reads per table. Other sub-1.0 rows are small absolute differences.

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
| Production files | 264 | 303 | 0.87x |
| Production lines | 53399 | 50907 | 1.05x |
| Production tokens | 607555 | 823385 | 0.74x |
| Test files | 187 | 148 | 1.26x |
| Test lines | 15648 | 14245 | 1.10x |

## Build, check, test and lint

| Metric | Blood | Goose | Ratio / note |
|---|---:|---:|---|
| release build (both compiler caches cold) | 15.28 s | 99.01 s | G/B 6.48x; Blood: ok (rc 0); Goose: ok (rc 0) |
| check (both compiler caches cold) | 2.00 s | 11.67 s | G/B 5.85x; Blood: ok (rc 0); Goose: ok (rc 0); main package + format check; full 148-suite make check sweep not measured |
| test suite (both compiler caches cold) | 24.36 s | 323.16 s | G/B 13.27x; Blood: ok listed=0 picked=653 executed=653 passed=653 failed=0 skipped=0 refused=0; Goose: bounded runner wall time 323.16 s; 123 passed, 7 timed out at 20.0 s per-suite bound, 18 failed; sum of per-suite times 1280.41 s (148/148 suites attempted; see .cache/benchmark/goose_suites.json) |
| lint (both compiler caches cold) | 2.20 s | 6.95 s | G/B 3.16x; Blood: ok: 0 lint findings; Goose: ok (rc 0); linter build + lint run |

Command notes from the systems run:

Every row clears both compiler caches first: Blood removes `~/.cache/blood/objs`, `~/.cache/blood/v1/ws` and `plan.key`; Goose removes `.cache/goose/home/build`, `.cache/goose/xdg` and `.cache/goose/tmp`. Goose test times are the bounded per-suite Blood runner wall time (`tools/blood/goose-suite-times.blood`), because one whole-suite command exceeds the 1200 s systems bound; the row note also gives the per-suite sum and passed/timed-out/failed counts.

- **build**: Blood `rm -f blood/pypoe_blood; cd blood && ../tools/blood/blood build --release`; Goose `rm -rf .cache/goose/home/build .cache/goose/pypoe; tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`.
- **check**: Blood `cd blood && ../tools/blood/blood check --all-errors`; Goose `tools/goose-toolchain/goose check goose/main.goose --offline; tools/goose-toolchain/goose format --check goose tools/analysis`.
- **test**: Blood `cd blood && ../tools/blood/blood test`; Goose `tools/blood/blood run blood_tools.goose_suite_times.main -- --timeout 20 --jobs 4`.
- **lint**: Blood `cd blood && ../tools/blood/blood lint --format=compact`; Goose `tools/goose-toolchain/goose build tools/vendor/goose-lint/main.goose --offline -o .cache/goose/goose-lint; .cache/goose/goose-lint --deny-warnings goose`.

Raw results are in `.cache/benchmark/results.json` and `.cache/benchmark/systems.json`.

