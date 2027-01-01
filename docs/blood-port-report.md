# Blood port report

Branch: `refactor/blood`, created from `refactor/goose` at `0b6d8ae7`.
Blood toolchain: `0.0.28 (#de7e0ab5)`, Clang `18.1.3 (ubuntu1)` and lld 18,
unpacked without root under `.cache/blood-toolchain/` by
`tools/blood/setup-toolchain.sh`. `tools/blood/build-ffi.sh` builds the FFI
archives/plugin from source after that setup.
Goose comparison toolchain: prebuilt Goose `v2026.6` plus Ubuntu 24.04
development headers and pyooz Kraken sources under `.cache/goose-toolchain/`
by `tools/goose-toolchain/setup-toolchain.sh`.
Python oracle: 3.15.3 in `.venv`.

Data files in `blood/data/` are byte-identical copies of the 24 Goose data files.

## Verification block

Run on 2027-01-01 from the shared VM on the final integrated tree:

| Command | Result |
|---|---|
| `cd blood && ../tools/blood/blood check --all-errors` | `ok: check` |
| `cd blood && ../tools/blood/blood test` | **642 picked, 642 passed, 0 failed, 0 skipped, 0 refused** |
| `cd blood && ../tools/blood/blood build --release` | ok; `blood/pypoe_blood` is 3,549,736 bytes |
| `cd blood && ../tools/blood/blood lint --format=compact` | exits **0**; **0 lint findings** (advice and warnings) |
| `python3 tools/blood/mapping.py --check` | **148 total, 148 mapped, 0 missing** |
| `python3 tools/blood/compare-goose.py` | **Result: PASS** (9 valid export cases + 2 find cases) |
| `python3 tools/blood/parity.py` | **RESULT PASS** (missing-data-dir cases compare Blood with Goose directly; the Python wording difference is documented) |
| `python3 tools/blood/differential.py --write docs/blood-differential.md` | **41 cases: Blood = Goose 39, Blood != Goose 2** — both remaining cases are Goose parser bugs; see section 5 |
| `python3 tools/blood/differential_real.py` | **17 real-data cases: Blood = Goose 17/17; all three agree 13/17** (4 Goose+Blood vs Python wording/PyArrow differences; details in `docs/blood-real-differential.md`) |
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
- `table export` output is byte-identical across Python, Blood and the real
  Goose CLI for nine option combinations and two `table find` cases
  (`docs/blood-goose-parity.md`); `parity.py` passes.
- Table export supports loose files, GGPK archives, bundle indexes, stored and
  Kraken-compressed Ooz chunks, Parquet via Arrow/ZSTD, and shadow staging.
  The Blood `ItemClasses` Parquet file is byte-identical to Goose (`10,443`
  bytes, SHA-256 `bdfe0d52dba91e5737f234bbd3d1473eeaa34e67e564f37d17bd3c2b9b84b20f`).
- C FFI is real and callback-free: pyooz Kraken + Brotli, MagickWand + split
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
| Python original + tests | 276 + 175 files | kept as oracle; 82,732 production lines, 55,726 test lines |
| `tools/` | 198 files (76 non-vendor, 122 vendored) | shared CI/lint/analysis tooling; inventory in `docs/blood-tools-parity.md` |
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

- `python3 tools/blood/mapping.py --check` reports **148 total, 148 mapped,
  0 missing**; the generated table is `docs/blood-test-mapping.md`.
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

- `docs/blood-goose-parity.md` (generated by `tools/blood/compare-goose.py`):
  nine `table export` option sets and two `table find` cases produce identical
  bytes/exit codes across Python, Blood and Goose.
- `tools/blood/parity.py`: **RESULT PASS** across export/find/missing-dir/help
  and CLI error slices; the Python-only wording difference for missing data is
  documented and the missing-dir cases compare Blood directly with Goose.
- `docs/blood-cli-parity.md`: CLI evidence: 73 `rejections.tsv` rows, 514
  `unique export --all` files byte-identical to Goose, temporary-cwd execution,
  completion/config/unique/build-verify/table-catalog/wiki-native errors, and
  the full route list.
- Parquet `ItemClasses` bytes and SHA-256 match Goose; Kraken compressed and
  malformed streams are tested; MagickWand raw DDS and PNG failure paths are
  tested; storage Ooz/Kraken/Brotli and bundle index paths are tested.

## 5. Differential evidence (Blood vs Goose vs Python)

`tools/blood/differential.py --write docs/blood-differential.md` generates
shared bundle-index synthetic DAT fixtures from `blood/data/schema.tsv` and
runs the Blood release binary, built Goose binary and Python oracle on the
same argv.

Result: **41 cases; Blood = Goose on 39; Blood != Goose on 2; Blood = Goose =
Python on 30; Blood = Goose with only Python differing on 9.** Detail and
file hashes are in `docs/blood-differential.md`.

The two remaining Blood-vs-Goose differences are both the same Goose CLI
parser bug:

| Case | Cause |
|---|---|
| `skill export` | Both Blood and Python accept the documented `--data-dir`/`--patch` options. Goose's parser rejects them with `unrecognized arguments: --data-dir` (and suggests `Did you mean '--data-dir'?`). Goose itself disagrees with the Python oracle here, so this is not a Blood regression. |
| `incursion export` | Same Goose parser rejection of documented `--data-dir`/`--patch`; Blood and Python accept the options. Written reason in `docs/blood-differential.md` Notes. |

The nine Blood = Goose / Python-differs cases are `wiki compare`, `wiki
audit`, `item export`, `ascendancy export`, `module export`, `gem find`, and
the three error-case wordings recorded in `docs/blood-differential.md`. The
differential suite is synthetic-fixture evidence; real-data evidence is the
separate run below.

**Real game-data differential.** `tools/blood/differential_real.py` runs 17
table find/export cases against the largest real dataset in the repository:
the real extracted PoE 1 `tests/fixtures/minimal_data/Data/ItemClasses.datc64`
(build `3.30.0.6`, from `Bundles2/Folders/6/data.datc64.bundle.bin`, SHA-256
`aa63d34e43ed7dbf0fbad5272bc5a235a70bdd6246bd8234fe2c62ec542b0038`). Result:
**Blood = Goose 17/17; all three agree 13/17.** The four triple differences
are Goose+Blood vs Python wording/PyArrow absence (JSON output-dir/unknown
table wording, missing-dir wording, Python missing PyArrow for Parquet).
`goose/tests/fixtures/replay/files.b64` is documented synthetic and is not
counted as real data. Full details are in `docs/blood-real-differential.md`.

## 6. FFI, codecs, storage and build

- `blood/package.blood` declares extern services `StorageCodec`, `TextureCodec`,
  `SelectionRegex`, `TableIo`, `ParquetCodec`, backed by
  `ffi/pypoe_codec.cpp`, `ffi/texture_codec.c`, `ffi/dds_codec.c`,
  `ffi/table_io.cpp`, `selection/regex.c`. No caller-filled codec callback is
  used in the final paths.
- Ooz/Kraken: pyooz `Kraken_Decompress` + Brotli; bundled index, directory and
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
- **Remaining design debt.** `routes_parse` still owns both option parsing and
  some CLI-wide helpers; bulk driver code carries data-specific projection
  helpers; `root/cli_item.blood` is still large (1,161 lines); `root/cli_support.blood`
  is now 428 lines, with table loading in `root/cli_table_loader.blood` (158
  lines) and artwork staging in `root/cli_artwork.blood` (175 lines). There are no
  remaining tracked build binaries or workspace-absolute RPATHs.

## 8. Tools, scripts and docs

- **Goose comparison toolchain**: `tools/goose-toolchain/setup-toolchain.sh`
  downloads prebuilt Goose v2026.6, unpacks Ubuntu 24.04 dev packages into a
  private sysroot, downloads/verifies pyooz 0.0.8 sources, repairs dev symlinks,
  writes `tools/goose-toolchain/goose` and `cc`, and supports
  `goose install-ooz`.
- **Blood tooling** (`tools/blood/`): `setup-toolchain.sh`, `build-ffi.sh`
  (rebuild FFI archives/plugin + Arrow runtime), `blood`/`clang` wrappers,
  `check.sh` (check/test/lint/build), `ci.sh` (Blood CI gate), `parity.py`,
  `compare-goose.py`, `differential.py`, `differential_real.py`, `benchmark.py`, `mapping.py`, `README.md`.
- **Docs**: `docs/blood-port-report.md` (this report),
  `docs/blood-test-mapping.md` (generated 148-suite mapping),
  `docs/blood-goose-parity.md` (generated table parity),
  `docs/blood-goose-matrix.md` (Goose self-matrix),
  `docs/blood-cli-parity.md` (CLI evidence),
  `docs/blood-differential.md` (Blood vs Goose vs Python cases),
  `docs/blood-real-differential.md` (real game-data differential),
  `docs/blood-vs-goose-benchmark.md` (same-machine release benchmark),
  `docs/blood-tools-parity.md` (tools/docs inventory and disposition).
- **Tools/docs scope**: `docs/blood-tools-parity.md` maps all 198 tool files
  and 35 docs: Blood-specific tools under `tools/blood/`, shared/inherited
  Goose tooling (CI scripts, `goose-analyze`, benchmark/release/wiki Python
  tools, vendored lint tree) retained as-is, and 27 inherited Goose docs. Goose
  shared tools and docs are not rewritten in Blood; the remaining gap is stated
  there explicitly.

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
5. **Full real game-data route parity.** The largest real dataset in the repo
   or Python fixtures is one extracted PoE 1 `Data/ItemClasses.datc64` from
   `tests/fixtures/minimal_data/Data/` — 22,081 bytes, build `3.30.0.6`,
   SHA-256 `aa63d34e...b0038` (source bundle
   `Bundles2/Folders/6/data.datc64.bundle.bin`). `differential_real.py` runs 17
   real-data cases: Blood = Goose 17/17 and all three agree 13/17 (4 differences
   are Goose+Blood vs Python wording/PyArrow absence). Full route-level
   real-data parity needs either all real `Data/*.datc64` for one PoE 1 patch
   or a real PoE 2 folder with `Bundles2/_.index.bin`, its `.bundle.bin` files
   and the matching patch. `goose/tests/fixtures/replay/files.b64` is synthetic
   and is not parity evidence.
6. **Goose suite failures.** `release/catalog` and `release/special_binary`
   need `lua5.1` installed in this VM. Goose's own test harness fails on
   `articles`/`gem_format` invalid test names, `storage`/`packed`/`translations`/
   `replay` generated-C/harness errors, and `local_client`/`validation`
   expectations. Fixing those needs a newer/pinned `goose-test` framework or
   permission to patch the Goose test harness (Goose source is untouched).
7. **Optional network capabilities.** Full `build download`, live `wiki`
   login/publish/verify/compare/audit, and upstream `schema generate` need
   network access/credentials/approval; current behavior matches Goose native
   unavailability.
8. **Tools/docs scope confirmation.** Confirm whether shared Goose CI/Python
   tools and the 27 Goose docs must be rewritten in Blood, or whether the
   current shared tooling plus Blood wrappers and `docs/blood-tools-parity.md`
   disposition is accepted.
9. **Design debt.** `routes_parse` and `cli_item` remain the largest modules;
   further splitting is optional cleanup, not a behavior gap. Dead gem archive
   helper functions were removed; the uncut test now builds a real `GemData`
   fixture and checks `capture_gem_source` records, references and diagnostics.

## 10. Benchmark: Blood vs Goose (same machine, release builds)

Full method and per-case details are in `docs/blood-vs-goose-benchmark.md`;
the standalone document is generated by
`python3 tools/blood/benchmark.py --measure-systems --write docs/blood-vs-goose-benchmark.md`.
The same tables are reproduced below.

### Machine and binaries

- Platform: `Linux-7.0.0-38-generic-x86_64-with-glibc2.39` (`x86_64`), kernel `7.0.0-38-generic`
- CPU: AMD Ryzen 7 3800X 8-Core Processor (4 logical CPUs)
- Memory: 15.6 GiB
- Blood: `PyPoE 2.0.0` via `tools/blood/blood build --release`
- Goose: `PyPoE 2.0.0` via `tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`

### Method

- Warm best-of-5 wall time: one verification/warmup run, then five fresh workdir runs; the
  minimum wall time is reported in milliseconds.
- Peak RSS: maximum `ru_maxrss` (KiB to MiB) over the five measured runs (`os.wait4`).
- Startup: warm best-of-5 wall time for `--version`; Blood **1.99 ms**, Goose **6.87 ms**.
  The same measured startup baseline applies to every CLI case (the two columns repeat it so each row is self-contained).
- Fresh work directory per run; output directories never pre-exist. Placeholders `{OUT}`, `{OUTFILE}`,
  `{OUTIMG}`, `{CFG}`, `{TMPCACHE}` and `{SCHEMA}` are per-implementation work paths and are normalized
  before hashing stdout/stderr.
- Fixture provenance: generated under `.cache/benchmark/fixture/` from `blood/data/schema.tsv` using
  the shared differential builder, plus item, passive and mastery DDS artwork with an alias file and a
  Brotli-compressed DDS payload. Real-data table cases use `tests/fixtures/minimal_data/Data/ItemClasses.datc64`
  (22,081 bytes, build 3.30.0.6, SHA-256 `aa63d34e...b0038`).
- ImageMagick note: Blood uses the unpacked ImageMagick 6 `libMagickWand-6.Q16`; Goose dynamically
  loads an ImageMagick 7 soname. This VM has ImageMagick 6 only, so the benchmark runtime exposes the
  ABI-compatible symbols through `.cache/benchmark/magick7/libMagickWand-7.Q16HDRI.so.10` for Goose.
  Both ports therefore call the same ImageMagick 6 codec library; PNG byte hashes are checked equally.
- Ratio = Goose wall ms / Blood wall ms. A ratio above 1.00 means Blood is faster; below 1.00 means Goose is faster.

### Results

| Group | Case | Blood ms | Goose ms | Ratio (G/B) | Blood RSS MiB | Goose RSS MiB | Blood startup ms | Goose startup ms | Equal hash |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| cli | version | 1.72 | 6.03 | 3.51 | 5.79 | 12.32 | 1.99 | 6.87 | yes |
| cli | help | 1.73 | 6.04 | 3.49 | 5.88 | 11.75 | 1.99 | 6.87 | yes |
| cli | config show | 1.97 | 5.80 | 2.95 | 6.08 | 13.32 | 1.99 | 6.87 | yes |
| cli | config get language | 1.75 | 5.95 | 3.40 | 6.12 | 13.35 | 1.99 | 6.87 | yes |
| cli | config set | 3.90 | 7.86 | 2.02 | 6.11 | 13.57 | 1.99 | 6.87 | yes |
| cli | config unset | 2.08 | 6.83 | 3.28 | 6.07 | 13.50 | 1.99 | 6.87 | yes |
| unique | unique find | 12.84 | 7.37 | 0.57 | 10.29 | 17.61 | 1.99 | 6.87 | yes |
| unique | unique export lua | 9.33 | 7.77 | 0.83 | 10.35 | 17.08 | 1.99 | 6.87 | yes |
| unique | unique export wikitext | 9.04 | 7.44 | 0.82 | 10.41 | 17.49 | 1.99 | 6.87 | yes |
| table | table find real | 3.97 | 6.46 | 1.63 | 6.63 | 14.10 | 1.99 | 6.87 | yes |
| table | table find all real | 4.18 | 7.32 | 1.75 | 6.57 | 14.11 | 1.99 | 6.87 | yes |
| table | table find missing | 3.98 | 6.95 | 1.75 | 6.68 | 13.86 | 1.99 | 6.87 | yes |
| table | table export real default | 6.31 | 7.08 | 1.12 | 8.84 | 15.82 | 1.99 | 6.87 | yes |
| table | table export real compact | 5.95 | 7.23 | 1.22 | 8.82 | 17.49 | 1.99 | 6.87 | yes |
| table | table export real objects | 6.30 | 7.41 | 1.18 | 8.66 | 15.98 | 1.99 | 6.87 | yes |
| table | table export real ascii | 6.29 | 7.72 | 1.23 | 8.82 | 15.95 | 1.99 | 6.87 | yes |
| table | table export real record-length | 6.27 | 6.72 | 1.07 | 8.73 | 15.59 | 1.99 | 6.87 | yes |
| table | table export real virtual-fields | 5.70 | 6.68 | 1.17 | 8.82 | 15.94 | 1.99 | 6.87 | yes |
| table | table export real objects+compact+ascii | 5.91 | 7.19 | 1.22 | 8.78 | 15.77 | 1.99 | 6.87 | yes |
| table | table export real output file | 6.27 | 7.13 | 1.14 | 8.75 | 16.03 | 1.99 | 6.87 | yes |
| table | table export real output dir | 1.45 | 5.70 | 3.93 | 5.19 | 13.11 | 1.99 | 6.87 | yes |
| table | table export real parquet | 13.33 | 15.15 | 1.14 | 41.05 | 33.64 | 1.99 | 6.87 | yes |
| table | table export fixture default | 11.77 | 8.29 | 0.70 | 8.70 | 16.06 | 1.99 | 6.87 | yes |
| table | table catalog | 67.82 | 13.09 | 0.19 | 8.99 | 18.12 | 1.99 | 6.87 | yes |
| schema | schema generate | 6.84 | 7.70 | 1.13 | 6.85 | 14.75 | 1.99 | 6.87 | yes |
| build | build verify | 2.12 | 6.23 | 2.94 | 6.05 | 12.55 | 1.99 | 6.87 | yes |
| build | build download offline | 2.24 | 6.31 | 2.81 | 5.88 | 12.27 | 1.99 | 6.87 | yes |
| start | start | 1.80 | 7.35 | 4.09 | 5.96 | 15.11 | 1.99 | 6.87 | yes |
| item | item find | 4.22 | 11.01 | 2.61 | 7.72 | 15.43 | 1.99 | 6.87 | yes |
| item | item export wikitext | 13.41 | 13.71 | 1.02 | 8.01 | 16.49 | 1.99 | 6.87 | yes |
| item | item export lua | 14.33 | 13.60 | 0.95 | 7.91 | 16.43 | 1.99 | 6.87 | yes |
| item | item export png item+flask composition | 18.71 | 18.64 | 1.00 | 14.79 | 23.84 | 1.99 | 6.87 | yes |
| item | item export dds | 15.14 | 13.94 | 0.92 | 8.09 | 17.05 | 1.99 | 6.87 | yes |
| item | item export md5sum | 14.62 | 14.95 | 1.02 | 8.01 | 19.32 | 1.99 | 6.87 | yes |
| mod | mod export fixture | 18.66 | 10.16 | 0.54 | 7.96 | 15.91 | 1.99 | 6.87 | yes |
| mod | mod export lua | 18.26 | 9.64 | 0.53 | 7.88 | 16.26 | 1.99 | 6.87 | yes |
| passive | passive export fixture | 15.39 | 13.10 | 0.85 | 7.81 | 16.27 | 1.99 | 6.87 | yes |
| passive | passive export png alias+brotli | 20.29 | 16.29 | 0.80 | 14.66 | 22.76 | 1.99 | 6.87 | yes |
| mastery | mastery export fixture | 6.57 | 8.52 | 1.30 | 7.51 | 15.56 | 1.99 | 6.87 | yes |
| mastery | mastery export png alias+brotli | 10.19 | 13.17 | 1.29 | 14.36 | 22.39 | 1.99 | 6.87 | yes |
| ascendancy | ascendancy export | 5.59 | 7.03 | 1.26 | 7.45 | 15.40 | 1.99 | 6.87 | yes |
| area | area export | 33.31 | 7.93 | 0.24 | 8.07 | 15.82 | 1.99 | 6.87 | yes |
| monster | monster export | 24.66 | 7.58 | 0.31 | 8.00 | 15.79 | 1.99 | 6.87 | yes |
| map | map export series | 1.72 | 5.36 | 3.11 | 5.95 | 11.95 | 1.99 | 6.87 | yes |
| module | module export tags | 8.52 | 6.04 | 0.71 | 7.38 | 15.23 | 1.99 | 6.87 | yes |
| batch | batch export fixture | 1016.79 | 64.33 | 0.06 | 11.34 | 17.07 | 1.99 | 6.87 | yes |
| gem | gem find | 6.00 | 7.29 | 1.21 | 8.15 | 15.07 | 1.99 | 6.87 | yes |
| gem | gem check | 24.97 | 7.19 | 0.29 | 8.44 | 16.84 | 1.99 | 6.87 | yes |
| gem | gem export projection | 25.39 | 7.26 | 0.29 | 8.58 | 16.56 | 1.99 | 6.87 | yes |
| gem | gem inspect | 26.68 | 8.28 | 0.31 | 8.34 | 18.76 | 1.99 | 6.87 | yes |
| gem | gem package | 28.82 | 9.19 | 0.32 | 8.43 | 16.54 | 1.99 | 6.87 | yes |
| wiki | wiki compare native error | 2.00 | 5.49 | 2.74 | 5.88 | 12.28 | 1.99 | 6.87 | yes |
| wiki | wiki audit native error | 1.66 | 5.37 | 3.23 | 5.94 | 11.38 | 1.99 | 6.87 | yes |
| cli | reject repeated option | 1.72 | 5.50 | 3.20 | 5.81 | 12.01 | 1.99 | 6.87 | yes |
| route help | route help: start | 1.74 | 5.73 | 3.29 | 5.82 | 12.97 | 1.99 | 6.87 | yes |
| route help | route help: tui table | 1.78 | 6.02 | 3.39 | 5.74 | 12.82 | 1.99 | 6.87 | yes |
| route help | route help: config show | 1.62 | 5.57 | 3.43 | 5.78 | 11.91 | 1.99 | 6.87 | yes |
| route help | route help: config get | 1.74 | 5.42 | 3.12 | 5.75 | 11.92 | 1.99 | 6.87 | yes |
| route help | route help: config set | 1.67 | 6.09 | 3.66 | 5.81 | 11.89 | 1.99 | 6.87 | yes |
| route help | route help: config unset | 1.65 | 5.90 | 3.58 | 5.72 | 11.96 | 1.99 | 6.87 | yes |
| route help | route help: unique find | 1.97 | 6.49 | 3.30 | 5.81 | 11.86 | 1.99 | 6.87 | yes |
| route help | route help: unique export | 1.92 | 6.21 | 3.23 | 5.85 | 11.93 | 1.99 | 6.87 | yes |
| route help | route help: item find | 1.97 | 6.44 | 3.27 | 5.78 | 11.97 | 1.99 | 6.87 | yes |
| route help | route help: item export | 1.87 | 6.34 | 3.38 | 5.75 | 11.92 | 1.99 | 6.87 | yes |
| route help | route help: mod export | 2.16 | 6.61 | 3.06 | 5.77 | 12.88 | 1.99 | 6.87 | yes |
| route help | route help: passive export | 1.91 | 6.28 | 3.29 | 5.96 | 12.04 | 1.99 | 6.87 | yes |
| route help | route help: area export | 1.92 | 6.22 | 3.24 | 5.81 | 11.92 | 1.99 | 6.87 | yes |
| route help | route help: ascendancy export | 1.76 | 5.98 | 3.40 | 5.82 | 12.05 | 1.99 | 6.87 | yes |
| route help | route help: skill export | 1.79 | 6.52 | 3.64 | 5.84 | 13.03 | 1.99 | 6.87 | yes |
| route help | route help: monster export | 2.13 | 6.30 | 2.96 | 5.84 | 11.95 | 1.99 | 6.87 | yes |
| route help | route help: mastery export | 1.79 | 6.16 | 3.45 | 5.87 | 12.02 | 1.99 | 6.87 | yes |
| route help | route help: incursion export | 1.84 | 6.49 | 3.53 | 5.82 | 12.43 | 1.99 | 6.87 | yes |
| route help | route help: table find | 1.86 | 6.35 | 3.41 | 5.93 | 12.78 | 1.99 | 6.87 | yes |
| route help | route help: table export | 1.86 | 5.75 | 3.10 | 5.75 | 12.89 | 1.99 | 6.87 | yes |
| route help | route help: table catalog | 1.67 | 5.68 | 3.41 | 5.83 | 12.95 | 1.99 | 6.87 | yes |
| route help | route help: map export | 1.94 | 5.81 | 2.99 | 5.74 | 12.54 | 1.99 | 6.87 | yes |
| route help | route help: module export | 1.72 | 5.87 | 3.42 | 5.98 | 11.98 | 1.99 | 6.87 | yes |
| route help | route help: batch export | 1.82 | 6.26 | 3.45 | 5.80 | 12.91 | 1.99 | 6.87 | yes |
| route help | route help: gem find | 1.85 | 6.54 | 3.53 | 5.81 | 12.68 | 1.99 | 6.87 | yes |
| route help | route help: gem check | 1.94 | 5.89 | 3.04 | 5.83 | 12.92 | 1.99 | 6.87 | yes |
| route help | route help: gem inspect | 2.01 | 6.23 | 3.09 | 5.78 | 12.44 | 1.99 | 6.87 | yes |
| route help | route help: gem export | 1.78 | 6.41 | 3.59 | 5.82 | 12.98 | 1.99 | 6.87 | yes |
| route help | route help: gem package | 1.81 | 5.76 | 3.18 | 5.87 | 12.86 | 1.99 | 6.87 | yes |
| route help | route help: build download | 1.74 | 5.64 | 3.24 | 5.80 | 12.96 | 1.99 | 6.87 | yes |
| route help | route help: build verify | 1.89 | 6.05 | 3.20 | 5.82 | 12.83 | 1.99 | 6.87 | yes |
| route help | route help: schema generate | 1.71 | 5.74 | 3.35 | 5.82 | 12.00 | 1.99 | 6.87 | yes |
| route help | route help: wiki compare | 1.70 | 5.75 | 3.38 | 5.75 | 12.10 | 1.99 | 6.87 | yes |
| route help | route help: wiki review | 1.75 | 5.63 | 3.21 | 5.77 | 11.87 | 1.99 | 6.87 | yes |
| route help | route help: wiki publish | 1.71 | 5.49 | 3.20 | 5.88 | 11.88 | 1.99 | 6.87 | yes |
| route help | route help: wiki verify | 1.69 | 5.52 | 3.27 | 5.88 | 11.96 | 1.99 | 6.87 | yes |
| route help | route help: wiki login | 1.69 | 5.47 | 3.24 | 5.92 | 11.96 | 1.99 | 6.87 | yes |
| route help | route help: wiki audit | 1.76 | 6.11 | 3.48 | 5.82 | 11.96 | 1.99 | 6.87 | yes |
| route help | route help: site export | 1.76 | 5.62 | 3.19 | 5.83 | 11.82 | 1.99 | 6.87 | yes |
| cli | completion bash | 1.70 | 5.38 | 3.16 | 5.88 | 12.16 | 1.99 | 6.87 | yes |
| cli | completion zsh | 1.69 | 5.54 | 3.28 | 6.02 | 12.05 | 1.99 | 6.87 | yes |
| cli | completion fish | 1.78 | 5.84 | 3.28 | 6.07 | 12.02 | 1.99 | 6.87 | yes |
| cli | completion powershell | 1.90 | 5.91 | 3.12 | 6.00 | 12.09 | 1.99 | 6.87 | yes |

Timed equal-output cases: **97**.

### Verdict

Blood is faster in **77/97** equal-output cases and Goose is faster in **20/97**.
The median Goose/Blood ratio is **3.06x** and the geometric mean is **1.80x**;
excluding startup-dominated `route help` cases the geometric mean is **1.20x**.
Blood wins mainly on startup, pure CLI/help/diagnostic routes and several table exports;
Goose wins on batch export, area/gem/mod export and passive PNG artwork.

Biggest Blood wins: start (4.09x), table export real output dir (3.93x), route help: config set (3.66x).
Biggest Goose wins: batch export fixture (0.06x), table catalog (0.19x), area export (0.24x).

### Excluded cases


| Case | Reason |
|---|---|
| skill export parser bug | Goose rejects documented --data-dir/--patch (parser bug); not equal-output |
| incursion export parser bug | Goose rejects documented --data-dir (parser bug); not equal-output |

No equal-output verification mismatches were found.

### Production code size

Production files exclude `*_tests.blood` and `*.test.goose`. Tokens are counted with a simple
lexer regex (`identifiers | integer literals | single non-space characters`), not a full compiler lexer.

| Metric | Blood | Goose | Blood / Goose |
|---|---:|---:|---:|
| Production files | 253 | 303 | 0.83x |
| Production lines | 50800 | 50907 | 1.00x |
| Production tokens | 576609 | 823231 | 0.70x |
| Test files | 187 | 148 | 1.26x |
| Test lines | 15453 | 14245 | 1.08x |

### Build, check, test and lint

| Metric | Blood | Goose | Ratio / note |
|---|---:|---:|---|
| release build (Blood warm cache) | 0.56 s | 181.37 s | G/B 321.57x; Blood: ok (rc 0); Goose: ok (rc 0) |
| check | 0.02 s | 24.29 s | G/B 1428.76x; Blood: ok (rc 0); Goose: ok (rc 0); main package + format check; full 148-suite make check sweep not measured |
| test suite | 13.56 s | >= 900.04 s (not completed) | Blood: ok listed=0 picked=642 executed=642 passed=642 failed=0 skipped=0 refused=0; Goose: stopped after 900 s; no suite summary (see .cache/benchmark/goose_test.log) |
| lint | 0.02 s | 11.46 s | G/B 636.56x; Blood: ok: 0 lint findings; Goose: ok (rc 0); linter build + lint run |

Command notes from the systems run:

Blood removes only the output binary before rebuilding, so its compiler cache is warm;
Goose removes `.cache/goose/home/build` and therefore builds from cold. Test verdict
caching is disabled for Blood because the Arrow library exceeds the cache size limit.

- **build**: Blood `rm -f blood/pypoe_blood; cd blood && ../tools/blood/blood build --release`; Goose `rm -rf .cache/goose/home/build .cache/goose/pypoe; tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`.
- **check**: Blood `cd blood && ../tools/blood/blood check --all-errors`; Goose `tools/goose-toolchain/goose check goose/main.goose --offline; tools/goose-toolchain/goose format --check goose tools/analysis`.
- **test**: Blood `cd blood && ../tools/blood/blood test`; Goose `bash tools/ci/goose-tests.sh`.
- **lint**: Blood `cd blood && ../tools/blood/blood lint --format=compact`; Goose `tools/goose-toolchain/goose build tools/vendor/goose-lint/main.goose --offline -o .cache/goose/goose-lint; .cache/goose/goose-lint --deny-warnings goose`.

Raw results are in `.cache/benchmark/results.json` and `.cache/benchmark/systems.json`.
