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
| `cd blood && ../tools/blood/blood test` | **642 picked, 642 passed, 0 failed, 0 skipped, 0 refused** |
| `cd blood && ../tools/blood/blood build --release` | ok; `blood/pypoe_blood` is 3,549,736 bytes |
| `cd blood && ../tools/blood/blood lint --format=compact` | exits **0**; **0 lint findings** (advice and warnings) |
| `tools/blood/blood run tools/blood/mapping.blood -- --check` | **148 total, 148 mapped, 0 missing** |
| `tools/blood/blood run tools/blood/compare-goose.blood` | **Result: PASS** (9 valid export cases + 2 find cases) |
| `tools/blood/blood run tools/blood/parity.blood` | **RESULT PASS** (Blood vs Goose export/find/missing-dir/help cases) |
| `tools/blood/blood run tools/blood/differential.blood -- --write docs/blood-differential.md` | **41 cases: Blood = Goose 39, Blood != Goose 2** — both remaining cases are Goose parser bugs; see section 5 |
| `tools/blood/blood run tools/blood/differential_real.blood` | **17 real-data cases: Blood = Goose 17/17** (details in `docs/blood-real-differential.md`) |
| Goose self-matrix (`docs/blood-goose-matrix.md`) | **133 Goose suites passed, 7 failed, 8 compile/link failed** out of 148, with `--native --permissive --allow-skipped`. **This tests Goose itself in this VM; it is not a Blood-vs-Goose differential matrix.** |

## Verdict first

**Every Goose area has a Blood port, all 148 Goose test suites map to Blood
tests, the package is green with zero lint findings, and every root CLI route
is wired to a real driver or an exact Goose-native error.** Blood matches
Goose on 39 of 41 synthetic differential cases (the remaining two are Goose
CLI parser rejection bugs) and on 17 of 17 real-game-data differential cases.
The remaining depth gaps are listed in section 9.

The Blood tree has **253 production `.blood` files (50,800 physical lines)**
and **187 test files (15,453 physical lines, 642 `test` blocks)** across:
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
**253 production files / 50,800 lines**, **187 test files / 15,453 lines**,
**642 test blocks**.

| Area | Prod files | Prod lines | Test files | Test lines | Tests |
|---|---:|---:|---:|---:|---:|
| `(top-level)` | 3 | 389 | 1 | 134 | 2 |
| `areas` | 1 | 842 | 1 | 87 | 2 |
| `bench` | 17 | 1,920 | 1 | 286 | 15 |
| `browser` | 1 | 106 | 1 | 24 | 2 |
| `formats` | 9 | 1,933 | 9 | 1,069 | 43 |
| `game` | 12 | 3,077 | 6 | 1,300 | 42 |
| `gems` | 18 | 4,489 | 2 | 755 | 25 |
| `incursion` | 2 | 149 | 2 | 93 | 5 |
| `knowledge` | 11 | 2,037 | 4 | 287 | 11 |
| `maintainer` | 44 | 7,681 | 30 | 1,711 | 71 |
| `maps` | 3 | 180 | 3 | 118 | 6 |
| `modifiers` | 3 | 420 | 3 | 196 | 8 |
| `monsters` | 1 | 338 | 3 | 172 | 7 |
| `passives` | 5 | 645 | 5 | 359 | 11 |
| `patch_report` | 1 | 530 | 1 | 66 | 5 |
| `profiling` | 30 | 2,456 | 20 | 709 | 42 |
| `release` | 4 | 2,126 | 3 | 331 | 11 |
| `root` | 77 | 18,646 | 86 | 6,624 | 299 |
| `selection` | 1 | 58 | 1 | 116 | 4 |
| `source` | 1 | 743 | 1 | 199 | 6 |
| `storage` | 5 | 900 | 1 | 260 | 8 |
| `support` | 1 | 32 | 1 | 38 | 2 |
| `tables` | 3 | 1,117 | 2 | 519 | 15 |
| **Total** | **253** | **50,800** | **187** | **15,453** | **642** |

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

- `tools/blood/blood run tools/blood/mapping.blood -- --check` reports
  **148 total, 148 mapped, 0 missing**; the generated table is
  `docs/blood-test-mapping.md`.
- **152 Blood test files** contain `// Goose suite:` mapping headers; every
  mapped file has at least two `test` blocks. A test-depth pass strengthened
  43 then 28 small single-test suites (71 files in total).
- `blood test` runs **642 tests**, all passing, with 0 refused and 0 skipped.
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

**Real game-data differential.** `tools/blood/differential_real.blood` runs 17
table find/export cases against the largest real dataset in the repository:
the real extracted PoE 1 `tests/fixtures/minimal_data/Data/ItemClasses.datc64`
(build `3.30.0.6`, from `Bundles2/Folders/6/data.datc64.bundle.bin`, SHA-256
`aa63d34e43ed7dbf0fbad5272bc5a235a70bdd6246bd8234fe2c62ec542b0038`). Result:
**Blood = Goose 17/17.** `goose/tests/fixtures/replay/files.b64` is documented
synthetic and is not counted as real data. Full details are in
`docs/blood-real-differential.md`.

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
  behavior stayed identical: check/lint 0 findings, 642/642 tests and the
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
  package in `toolkit/` (`common.blood`, `fixture.blood`, one module per tool,
  and split benchmark measure/systems/stats/results/report modules) declared in the root
  `workspace.blood`. The existing `parity.blood`, `compare-goose.blood`,
  `differential.blood`, `differential_real.blood`, `benchmark.blood`,
  `goose-suite-times.blood` and `mapping.blood` paths are thin CLI wrappers
  around the package entries, so existing commands keep working. The package
  `fixture.blood` module regenerates synthetic DAT fixtures from
  `blood/data/schema.tsv`; differential runs build their fixture tree, and
  `differential.blood -- --build-benchmark-fixtures DIR` builds the benchmark
  fixture tree (no checked-in fixture directories). `benchmark.blood` shares
  the package's process, format and fixture helpers instead of duplicating
  them.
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
5. **Full real game-data route parity — exact files needed.** The only real
   dataset in the repo is one extracted PoE 1 `Data/ItemClasses.datc64` from
   `tests/fixtures/minimal_data/Data/` — 22,081 bytes, build `3.30.0.6`,
   SHA-256 `aa63d34e...b0038` (source bundle
   `Bundles2/Folders/6/data.datc64.bundle.bin`). `differential_real.blood` runs
   17 real-data cases: Blood = Goose 17/17. To run every route on
   real data, provide either side below:
   - **PoE 1 (build 3.30.0.9, the default; 3.30.0.6 also accepted):**
     one extracted flat tree `<data-dir>/Data/` with **999 `*.datc64` files**,
     one for each of the 999 game-1 table stems in `blood/data/tables.tsv`
     (for example `ItemClasses.datc64`, `BaseItemTypes.datc64`, `Mods.datc64`,
     `Stats.datc64`, `PassiveSkills.datc64`, `SkillGems.datc64`,
     `WorldAreas.datc64`, `MonsterVarieties.datc64`, `Tags.datc64`,
     `ClientStrings.datc64`). For a non-English language also supply
     **999 localized files per language** under `Data/<Language>/` for the 10
     languages (`French`, `German`, `Portuguese`, `Russian`, `Spanish`, `Thai`,
     `Simplified Chinese`, `Traditional Chinese`, `Korean`, `Japanese`);
     English needs no localized tree. A GGPK alternative is
     `<data-dir>/Content.ggpk` containing `Bundles2/_.index.bin` and every
     referenced bundle entry (no loose `Data/` needed).
   - **PoE 2 (default build 1.0.0.5.2; also 1.0.0.1, 1.0.0.2.6, 1.0.1.1):**
     for 1.0.0.5.2, **1,398 `*.datc64` files** in
     `<data-dir>/Data/Balance/` (or flat `<data-dir>/Data/`) for the 1,398
     table stems at that patch in `blood/data/tables.tsv` (for example
     `BaseItemTypes`, `ItemClasses`, `SkillGems`, `GemEffects`,
     `GrantedEffects`, `GrantedEffectsPerLevel`, `Stats`, `Mods`,
     `PassiveSkills`, `WorldAreas`, `MonsterVarieties`, `Tags`,
     `ClientStrings`, `ItemVisualIdentity`); builds 1.0.0.1 and 1.0.0.2.6 use
     1,398 stems, build 1.0.1.1 uses 1,400, and the union across supported
     patches is 1,400 stems. For a non-English language, **1,398 localized
     files per language** under `Data/Balance/<Language>/` (or the fallback
     `Data/<Language>/`) for the same 10 languages; keywords stay English.
     The bundle-index alternative is `<data-dir>/Bundles2/_.index.bin` plus
     every referenced `<name>.bundle.bin` in `<data-dir>/Bundles2/` (or inside
     `Content.ggpk`); `table catalog` also reads that index.
   - **Non-table files used by specific routes:** **27** `*.csd` files under
     `Data/StatDescriptions/` (fallback `Metadata/StatDescriptions/`) for mod,
     gem and skill stat text (the exact 27 names are in the manifest); **4**
     object-stat parents `Metadata/Characters/Character.ot`,
     `Metadata/Monsters/Monster.ot`, and fallback `Data/Characters/Character.ot`,
     `Data/Monsters/Monster.ot`; `Art/Textures/Interface/LoadingImages/` (one
     DDS/PNG per distinct path referenced by `WorldAreas.LoadingScreens`);
     `Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/GemHoverImage/`
     (one `GemHoverImage<id>.dds` per distinct gem id referenced by `SkillGems`
     and `GemEffects`); and `Art/2DArt/` DDS/PNG files referenced by
     `BaseItemTypes.ItemVisualIdentity` and passive `PassiveSkills` icon paths
     (one image per referenced artwork name, plus the alias file for passive
     alias+brotli runs). Synthetic artwork already covers the code paths.
   - **Exact manifest:** every required path and table name is listed in
     `docs/real-game-data-needed.txt` (999 PoE 1 tables, 1,398 PoE 2 tables,
     localized counts, 27 `.csd`, 4 `.ot`, artwork directory rules, bundle rules).
     Bundle counts are data-dependent, so provide all bundles named by
     `_.index.bin` rather than a fixed subset.
     `goose/tests/fixtures/replay/files.b64` is synthetic and is not parity
     evidence.
6. **Goose suite results and failures.** The whole-suite 900 s cut was replaced
   with a bounded per-suite run: all 148 suites attempted with a 20 s per-suite
   bound (28 s outer guard, 4 parallel jobs). Result: **121 passed, 9 timed out
   at 20 s, 18 failed**; bounded runner wall time **284.51 s**; sum of
   per-suite times **1,111.88 s**. (An earlier run under heavy shared-machine
   load gave 100 passed, 38 timed out, 10 failed, 2,182.70 s sum; suite status
   varies with load at the fixed bound.) Every suite, its time and status is
   in `docs/goose-suite-times.md` (raw data: `.cache/benchmark/goose_suites.json`).
   The failures are Goose-side harness/source failures (native compile/link
   errors or test-framework assertion failures such as numeric `t.it` names
   and report tests with no assertions), not Blood failures. `lua5.1` is absent in this VM for `release/catalog` and
   `release/special_binary`; the other failures need a newer/pinned
   `goose-test` framework or permission to patch the Goose test harness (Goose
   source is untouched).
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
   was removed to keep one JSON grammar, accepting about 5 ms slower `unique
   find` than Goose (which embeds the snapshot at compile time).

## 10. Benchmark: Blood vs Goose (same machine, release builds)

Full method and per-case details are in `docs/blood-vs-goose-benchmark.md`;
the standalone document is generated by
`tools/blood/blood run tools/blood/benchmark.blood -- --measure-systems --write docs/blood-vs-goose-benchmark.md`.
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
- Startup: warm best-of-5 wall time for `--version`; Blood **1.93 ms**, Goose **6.53 ms**.
  The same measured startup baseline applies to every CLI case (the two columns repeat it so each row is self-contained).
- Fresh work directory per run; output directories never pre-exist. Placeholders `{OUT}`, `{OUTFILE}`, `{OUTIMG}`, `{CFG}`, `{TMPCACHE}` and `{SCHEMA}` are per-implementation work paths and normalized before hashing stdout/stderr.
- Fixture provenance: synthetic tree generated on demand from `blood/data/schema.tsv` into `.cache/benchmark/fixture` by `differential.blood -- --build-benchmark-fixtures`, plus item, passive and mastery DDS artwork with an alias file and a Brotli-compressed DDS payload. Real-data table cases use `tests/fixtures/minimal_data/Data/ItemClasses.datc64` (22,081 bytes, build 3.30.0.6, SHA-256 `aa63d34e...b0038`).
- Ratio = Goose wall ms / Blood wall ms. A ratio above 1.00 means Blood is faster; below 1.00 means Goose is faster.

## Results

| Group | Case | Blood ms | Goose ms | Ratio (G/B) | Blood RSS MiB | Goose RSS MiB | Blood startup ms | Goose startup ms | Equal hash |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| cli | version | 1.69 | 6.18 | 3.65 | 5.96 | 12.57 | 1.93 | 6.53 | yes |
| cli | help | 1.80 | 6.38 | 3.55 | 5.99 | 11.41 | 1.93 | 6.53 | yes |
| cli | config show | 1.94 | 6.63 | 3.42 | 5.83 | 13.27 | 1.93 | 6.53 | yes |
| cli | config get language | 2.04 | 6.70 | 3.29 | 6.09 | 12.02 | 1.93 | 6.53 | yes |
| cli | config set | 4.13 | 8.48 | 2.05 | 6.08 | 13.26 | 1.93 | 6.53 | yes |
| cli | config unset | 1.88 | 6.50 | 3.46 | 6.09 | 12.79 | 1.93 | 6.53 | yes |
| unique | unique find | 13.11 | 7.96 | 0.61 | 9.76 | 15.87 | 1.93 | 6.53 | yes |
| unique | unique export lua | 7.33 | 8.10 | 1.11 | 10.36 | 15.78 | 1.93 | 6.53 | yes |
| unique | unique export wikitext | 7.12 | 8.23 | 1.16 | 10.01 | 16.92 | 1.93 | 6.53 | yes |
| table | table find real | 3.84 | 6.93 | 1.80 | 6.32 | 13.53 | 1.93 | 6.53 | yes |
| table | table find all real | 4.15 | 7.53 | 1.82 | 6.43 | 13.34 | 1.93 | 6.53 | yes |
| table | table find missing | 3.55 | 6.95 | 1.96 | 6.18 | 13.23 | 1.93 | 6.53 | yes |
| table | table export real default | 6.13 | 7.40 | 1.21 | 8.24 | 14.72 | 1.93 | 6.53 | yes |
| table | table export real compact | 6.18 | 7.19 | 1.16 | 8.35 | 15.16 | 1.93 | 6.53 | yes |
| table | table export real objects | 6.07 | 7.73 | 1.27 | 8.25 | 15.29 | 1.93 | 6.53 | yes |
| table | table export real ascii | 6.39 | 8.11 | 1.27 | 8.03 | 15.71 | 1.93 | 6.53 | yes |
| table | table export real record-length | 6.27 | 7.73 | 1.23 | 8.40 | 15.75 | 1.93 | 6.53 | yes |
| table | table export real virtual-fields | 7.18 | 9.73 | 1.35 | 8.15 | 15.24 | 1.93 | 6.53 | yes |
| table | table export real objects+compact+ascii | 7.67 | 9.36 | 1.22 | 8.32 | 15.45 | 1.93 | 6.53 | yes |
| table | table export real output file | 7.06 | 9.49 | 1.34 | 8.04 | 15.61 | 1.93 | 6.53 | yes |
| table | table export real output dir | 1.77 | 7.33 | 4.14 | 4.91 | 13.33 | 1.93 | 6.53 | yes |
| table | table export real parquet | 16.43 | 18.94 | 1.15 | 40.90 | 30.76 | 1.93 | 6.53 | yes |
| table | table export fixture default | 10.06 | 9.75 | 0.97 | 8.14 | 15.34 | 1.93 | 6.53 | yes |
| table | table catalog | 15.44 | 13.71 | 0.89 | 9.05 | 17.69 | 1.93 | 6.53 | yes |
| schema | schema generate | 7.72 | 7.99 | 1.03 | 6.88 | 14.53 | 1.93 | 6.53 | yes |
| build | build verify | 1.90 | 7.00 | 3.68 | 5.80 | 12.19 | 1.93 | 6.53 | yes |
| build | build download offline | 2.18 | 6.98 | 3.20 | 5.73 | 11.37 | 1.93 | 6.53 | yes |
| start | start | 2.15 | 9.06 | 4.21 | 5.85 | 14.23 | 1.93 | 6.53 | yes |
| item | item find | 3.56 | 12.02 | 3.38 | 7.38 | 15.66 | 1.93 | 6.53 | yes |
| item | item export wikitext | 6.41 | 16.16 | 2.52 | 7.33 | 15.79 | 1.93 | 6.53 | yes |
| item | item export lua | 6.03 | 16.11 | 2.67 | 7.35 | 15.79 | 1.93 | 6.53 | yes |
| item | item export png item+flask composition | 9.51 | 20.11 | 2.11 | 14.16 | 23.55 | 1.93 | 6.53 | yes |
| item | item export dds | 5.86 | 17.42 | 2.97 | 7.45 | 15.93 | 1.93 | 6.53 | yes |
| item | item export md5sum | 6.36 | 15.04 | 2.36 | 7.24 | 18.08 | 1.93 | 6.53 | yes |
| mod | mod export fixture | 9.21 | 10.08 | 1.09 | 7.42 | 15.93 | 1.93 | 6.53 | yes |
| mod | mod export lua | 7.64 | 10.55 | 1.38 | 7.33 | 15.45 | 1.93 | 6.53 | yes |
| passive | passive export fixture | 7.87 | 15.08 | 1.92 | 7.45 | 15.24 | 1.93 | 6.53 | yes |
| passive | passive export png alias+brotli | 10.46 | 18.39 | 1.76 | 13.78 | 21.49 | 1.93 | 6.53 | yes |
| mastery | mastery export fixture | 3.41 | 8.56 | 2.51 | 7.08 | 15.25 | 1.93 | 6.53 | yes |
| mastery | mastery export png alias+brotli | 6.95 | 13.10 | 1.89 | 13.54 | 21.73 | 1.93 | 6.53 | yes |
| ascendancy | ascendancy export | 2.29 | 7.44 | 3.26 | 7.15 | 14.59 | 1.93 | 6.53 | yes |
| area | area export | 7.72 | 8.95 | 1.16 | 7.25 | 15.39 | 1.93 | 6.53 | yes |
| monster | monster export | 6.12 | 10.07 | 1.65 | 7.41 | 14.82 | 1.93 | 6.53 | yes |
| map | map export series | 1.97 | 7.61 | 3.86 | 5.75 | 11.38 | 1.93 | 6.53 | yes |
| module | module export tags | 5.22 | 7.93 | 1.52 | 7.14 | 15.14 | 1.93 | 6.53 | yes |
| batch | batch export fixture | 39.31 | 69.18 | 1.76 | 11.51 | 16.11 | 1.93 | 6.53 | yes |
| gem | gem find | 2.97 | 6.97 | 2.35 | 7.75 | 14.55 | 1.93 | 6.53 | yes |
| gem | gem check | 3.81 | 7.16 | 1.88 | 7.67 | 15.59 | 1.93 | 6.53 | yes |
| gem | gem export projection | 4.31 | 7.22 | 1.68 | 7.75 | 16.78 | 1.93 | 6.53 | yes |
| gem | gem inspect | 4.51 | 8.08 | 1.79 | 7.88 | 17.73 | 1.93 | 6.53 | yes |
| gem | gem package | 4.68 | 8.03 | 1.71 | 8.08 | 15.89 | 1.93 | 6.53 | yes |
| wiki | wiki compare native error | 1.82 | 5.51 | 3.03 | 5.79 | 11.16 | 1.93 | 6.53 | yes |
| wiki | wiki audit native error | 1.77 | 5.33 | 3.01 | 5.89 | 11.38 | 1.93 | 6.53 | yes |
| cli | reject repeated option | 1.73 | 5.57 | 3.23 | 5.63 | 11.32 | 1.93 | 6.53 | yes |
| route help | route help: start | 1.78 | 6.41 | 3.61 | 5.88 | 12.63 | 1.93 | 6.53 | yes |
| route help | route help: tui table | 1.79 | 5.76 | 3.21 | 5.94 | 12.93 | 1.93 | 6.53 | yes |
| route help | route help: config show | 1.76 | 6.04 | 3.42 | 6.11 | 11.95 | 1.93 | 6.53 | yes |
| route help | route help: config get | 1.82 | 6.07 | 3.33 | 5.85 | 11.94 | 1.93 | 6.53 | yes |
| route help | route help: config set | 1.80 | 5.89 | 3.27 | 5.87 | 11.27 | 1.93 | 6.53 | yes |
| route help | route help: config unset | 1.77 | 5.62 | 3.18 | 5.79 | 11.62 | 1.93 | 6.53 | yes |
| route help | route help: unique find | 1.78 | 5.58 | 3.14 | 5.96 | 11.81 | 1.93 | 6.53 | yes |
| route help | route help: unique export | 1.86 | 5.88 | 3.16 | 5.91 | 11.12 | 1.93 | 6.53 | yes |
| route help | route help: item find | 1.75 | 5.70 | 3.25 | 5.77 | 11.82 | 1.93 | 6.53 | yes |
| route help | route help: item export | 1.68 | 5.45 | 3.25 | 5.91 | 11.86 | 1.93 | 6.53 | yes |
| route help | route help: mod export | 1.81 | 5.64 | 3.12 | 5.98 | 11.96 | 1.93 | 6.53 | yes |
| route help | route help: passive export | 1.70 | 5.71 | 3.35 | 5.91 | 11.76 | 1.93 | 6.53 | yes |
| route help | route help: area export | 1.66 | 5.51 | 3.31 | 5.86 | 11.92 | 1.93 | 6.53 | yes |
| route help | route help: ascendancy export | 1.96 | 5.93 | 3.02 | 5.58 | 11.73 | 1.93 | 6.53 | yes |
| route help | route help: skill export | 1.75 | 5.89 | 3.36 | 5.84 | 11.79 | 1.93 | 6.53 | yes |
| route help | route help: monster export | 1.70 | 5.73 | 3.36 | 5.84 | 11.86 | 1.93 | 6.53 | yes |
| route help | route help: mastery export | 1.75 | 5.99 | 3.43 | 5.83 | 11.43 | 1.93 | 6.53 | yes |
| route help | route help: incursion export | 1.72 | 5.81 | 3.39 | 5.88 | 12.58 | 1.93 | 6.53 | yes |
| route help | route help: table find | 1.68 | 5.50 | 3.27 | 5.76 | 11.74 | 1.93 | 6.53 | yes |
| route help | route help: table export | 1.64 | 5.79 | 3.54 | 5.75 | 11.97 | 1.93 | 6.53 | yes |
| route help | route help: table catalog | 1.75 | 5.52 | 3.15 | 5.97 | 12.73 | 1.93 | 6.53 | yes |
| route help | route help: map export | 1.68 | 5.88 | 3.50 | 5.71 | 12.05 | 1.93 | 6.53 | yes |
| route help | route help: module export | 1.71 | 5.65 | 3.29 | 5.79 | 11.78 | 1.93 | 6.53 | yes |
| route help | route help: batch export | 1.73 | 5.43 | 3.14 | 5.85 | 12.00 | 1.93 | 6.53 | yes |
| route help | route help: gem find | 1.71 | 6.03 | 3.53 | 5.86 | 12.76 | 1.93 | 6.53 | yes |
| route help | route help: gem check | 1.86 | 6.23 | 3.35 | 5.86 | 11.91 | 1.93 | 6.53 | yes |
| route help | route help: gem inspect | 1.87 | 6.39 | 3.42 | 5.59 | 12.16 | 1.93 | 6.53 | yes |
| route help | route help: gem export | 1.83 | 5.72 | 3.12 | 5.78 | 12.02 | 1.93 | 6.53 | yes |
| route help | route help: gem package | 1.70 | 5.75 | 3.38 | 5.63 | 12.09 | 1.93 | 6.53 | yes |
| route help | route help: build download | 2.12 | 5.87 | 2.76 | 5.92 | 12.45 | 1.93 | 6.53 | yes |
| route help | route help: build verify | 1.80 | 5.70 | 3.17 | 5.67 | 11.76 | 1.93 | 6.53 | yes |
| route help | route help: schema generate | 1.69 | 5.78 | 3.43 | 5.59 | 11.89 | 1.93 | 6.53 | yes |
| route help | route help: wiki compare | 1.79 | 5.84 | 3.26 | 5.88 | 11.88 | 1.93 | 6.53 | yes |
| route help | route help: wiki review | 1.73 | 5.57 | 3.22 | 5.97 | 11.41 | 1.93 | 6.53 | yes |
| route help | route help: wiki publish | 2.08 | 5.47 | 2.64 | 5.90 | 11.71 | 1.93 | 6.53 | yes |
| route help | route help: wiki verify | 1.71 | 5.78 | 3.38 | 5.66 | 11.91 | 1.93 | 6.53 | yes |
| route help | route help: wiki login | 1.75 | 6.11 | 3.49 | 5.88 | 11.86 | 1.93 | 6.53 | yes |
| route help | route help: wiki audit | 1.75 | 5.88 | 3.36 | 5.82 | 11.90 | 1.93 | 6.53 | yes |
| route help | route help: site export | 1.80 | 5.82 | 3.24 | 5.75 | 11.68 | 1.93 | 6.53 | yes |
| cli | completion bash | 1.75 | 5.58 | 3.18 | 5.66 | 11.81 | 1.93 | 6.53 | yes |
| cli | completion zsh | 1.78 | 6.53 | 3.67 | 6.14 | 11.57 | 1.93 | 6.53 | yes |
| cli | completion fish | 1.93 | 5.56 | 2.89 | 6.12 | 11.61 | 1.93 | 6.53 | yes |
| cli | completion powershell | 1.86 | 5.72 | 3.08 | 6.00 | 11.92 | 1.93 | 6.53 | yes |

Timed equal-output cases: **97**.

### Verdict

Blood is faster in **94/97** equal-output cases and Goose is faster in **3/97**.
The median Goose/Blood ratio is **3.14x** and the geometric mean is **2.43x**;
excluding startup-dominated `route help` cases the geometric mean is **1.99x**.
Goose-faster cases in this run: unique find (0.61x), table export fixture default (0.97x), table catalog (0.89x).

Biggest Blood wins: start (4.21x), table export real output dir (4.14x), map export series (3.86x).
Biggest Goose wins: unique find (0.61x), table catalog (0.89x), table export fixture default (0.97x).

### Historical optimization results: before and after

This table preserves an earlier baseline of cases that were slower before the
table-layout/entry-cache/direct-write changes; current per-case results above
are authoritative. The changes cache decoded tables per command, scan
catalogue/schema rows without per-line string copies, cache gem schema layouts,
and write staged batch pages without a synced per-file write. Output hashes
stayed equal for every case.

| Case | Before Blood ms | Before Goose ms | Before G/B | After Blood ms | After Goose ms | After G/B |
|---|---:|---:|---:|---:|---:|---:|
| batch export fixture | 1016.79 | 64.33 | 0.06 | 39.31 | 69.18 | 1.76 |
| table catalog | 67.82 | 13.09 | 0.19 | 15.44 | 13.71 | 0.89 |
| area export | 33.31 | 7.93 | 0.24 | 7.72 | 8.95 | 1.16 |
| gem export projection | 25.39 | 7.26 | 0.29 | 4.31 | 7.22 | 1.68 |
| gem check | 24.97 | 7.19 | 0.29 | 3.81 | 7.16 | 1.88 |
| gem inspect | 26.68 | 8.28 | 0.31 | 4.51 | 8.08 | 1.79 |
| gem package | 28.82 | 9.19 | 0.32 | 4.68 | 8.03 | 1.71 |
| monster export | 24.66 | 7.58 | 0.31 | 6.12 | 10.07 | 1.65 |
| mod export lua | 18.26 | 9.64 | 0.53 | 7.64 | 10.55 | 1.38 |
| mod export fixture | 18.66 | 10.16 | 0.54 | 9.21 | 10.08 | 1.09 |
| passive export png alias+brotli | 20.29 | 16.29 | 0.80 | 10.46 | 18.39 | 1.76 |
| passive export fixture | 15.39 | 13.10 | 0.85 | 7.87 | 15.08 | 1.92 |

Earlier best-of-9/11 checks measured area export 5.57 ms Blood vs 8.50 ms Goose (1.53x), table catalog 13.44 ms vs 12.93 ms (0.96x) and table export real parquet 14.32 ms vs 15.95 ms (1.11x).
Persistent trade-off: `unique find` remains the largest Goose-faster case across runs (0.55-0.78x). Goose embeds the 504 KB `poe2db_uniques.json` at compile time, while Blood reads it and parses it with `std.json`. A second fast scanner was tried and removed: it duplicated JSON grammar to save about 5 ms, so the single full parser is kept for correctness and maintenance. Other sub-1.0 rows are small absolute differences.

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
| Production lines | 51202 | 50907 | 1.01x |
| Production tokens | 579432 | 823385 | 0.70x |
| Test files | 187 | 148 | 1.26x |
| Test lines | 15453 | 14245 | 1.08x |

## Build, check, test and lint

| Metric | Blood | Goose | Ratio / note |
|---|---:|---:|---|
| release build (both compiler caches cold) | 15.17 s | 104.90 s | G/B 6.91x; Blood: ok (rc 0); Goose: ok (rc 0) |
| check (both compiler caches cold) | 1.97 s | 13.15 s | G/B 6.66x; Blood: ok (rc 0); Goose: ok (rc 0); main package + format check; full 148-suite make check sweep not measured |
| test suite (both compiler caches cold) | 24.82 s | 284.51 s | G/B 11.46x; Blood: ok listed=0 picked=642 executed=642 passed=642 failed=0 skipped=0 refused=0; Goose: bounded runner wall time 284.51 s; 121 passed, 9 timed out at 20.0 s per-suite bound, 18 failed; sum of per-suite times 1111.88 s (148/148 suites attempted; see .cache/benchmark/goose_suites.json) |
| lint (both compiler caches cold) | 2.34 s | 6.74 s | G/B 2.87x; Blood: ok: 0 lint findings; Goose: ok (rc 0); linter build + lint run |

Command notes from the systems run:

Every row clears both compiler caches first: Blood removes `~/.cache/blood/objs`, `~/.cache/blood/v1/ws` and `plan.key`; Goose removes `.cache/goose/home/build`, `.cache/goose/xdg` and `.cache/goose/tmp`. Goose test times are the bounded per-suite Blood runner wall time (`tools/blood/goose-suite-times.blood`), because one whole-suite command exceeds the 1200 s systems bound; the row note also gives the per-suite sum and passed/timed-out/failed counts.

- **build**: Blood `rm -f blood/pypoe_blood; cd blood && ../tools/blood/blood build --release`; Goose `rm -rf .cache/goose/home/build .cache/goose/pypoe; tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`.
- **check**: Blood `cd blood && ../tools/blood/blood check --all-errors`; Goose `tools/goose-toolchain/goose check goose/main.goose --offline; tools/goose-toolchain/goose format --check goose tools/analysis`.
- **test**: Blood `cd blood && ../tools/blood/blood test`; Goose `tools/blood/blood run tools/blood/goose-suite-times.blood -- --timeout 20 --jobs 4`.
- **lint**: Blood `cd blood && ../tools/blood/blood lint --format=compact`; Goose `tools/goose-toolchain/goose build tools/vendor/goose-lint/main.goose --offline -o .cache/goose/goose-lint; .cache/goose/goose-lint --deny-warnings goose`.

Raw results are in `.cache/benchmark/results.json` and `.cache/benchmark/systems.json`.

