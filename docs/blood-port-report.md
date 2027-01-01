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
| `cd blood && ../tools/blood/blood test` | **641 picked, 641 passed, 0 failed, 0 skipped, 0 refused** |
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
and **187 test files (15,421 physical lines, 641 `test` blocks)** across:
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
  share `root/cli_support.blood` (399 lines) for options, table loading,
  publishing and errors.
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
**253 production files / 50,800 lines**, **187 test files / 15,421 lines**,
**641 test blocks**.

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
| `root` | 77 | 18,646 | 86 | 6,592 | 298 |
| `selection` | 1 | 58 | 1 | 116 | 4 |
| `source` | 1 | 743 | 1 | 199 | 6 |
| `storage` | 5 | 900 | 1 | 260 | 8 |
| `support` | 1 | 32 | 1 | 38 | 2 |
| `tables` | 3 | 1,117 | 2 | 519 | 15 |
| **Total** | **253** | **50,800** | **187** | **15,421** | **641** |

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
- `blood test` runs **641 tests**, all passing, with 0 refused and 0 skipped.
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
  is now 428 lines, with table loading in `root/cli_table_loader.blood` (155
  lines) and artwork staging in `root/cli_artwork.blood` (172 lines). There are no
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
   `cli_mod_passive.blood` (`cmp_*`) now share one bulk path in
   `root/cli_support.blood` for candidate paths, table loading, column/linked/
   list access, publication and artwork/checksum/PNG export. Artwork is written
   to a sibling staging directory and published only after drafts succeed, with
   destination-overlap checks; the item artwork test asserts that a blocked
   artwork destination leaves no draft behind. Compatibility wrappers remain
   only for callers outside those two files.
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
- Startup: warm best-of-5 wall time for `--version`; Blood **3.11 ms**, Goose **10.10 ms**.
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
| cli | version | 3.20 | 9.41 | 2.94 | 5.82 | 12.32 | 3.11 | 10.10 | yes |
| cli | help | 3.28 | 9.80 | 2.99 | 5.86 | 11.85 | 3.11 | 10.10 | yes |
| cli | config show | 3.51 | 8.54 | 2.43 | 6.19 | 13.55 | 3.11 | 10.10 | yes |
| cli | config get language | 7.70 | 44.23 | 5.74 | 6.11 | 13.36 | 3.11 | 10.10 | yes |
| cli | config set | 19.58 | 17.94 | 0.92 | 6.09 | 13.87 | 3.11 | 10.10 | yes |
| cli | config unset | 3.59 | 10.05 | 2.79 | 6.08 | 13.50 | 3.11 | 10.10 | yes |
| unique | unique find | 19.28 | 15.37 | 0.80 | 10.31 | 17.64 | 3.11 | 10.10 | yes |
| unique | unique export lua | 19.56 | 17.51 | 0.90 | 10.54 | 17.14 | 3.11 | 10.10 | yes |
| unique | unique export wikitext | 19.53 | 11.02 | 0.56 | 10.37 | 17.31 | 3.11 | 10.10 | yes |
| table | table find real | 5.23 | 10.19 | 1.95 | 6.68 | 13.99 | 3.11 | 10.10 | yes |
| table | table find all real | 17.00 | 25.19 | 1.48 | 6.75 | 13.93 | 3.11 | 10.10 | yes |
| table | table find missing | 6.77 | 12.60 | 1.86 | 6.71 | 13.82 | 3.11 | 10.10 | yes |
| table | table export real default | 20.53 | 60.42 | 2.94 | 8.68 | 16.31 | 3.11 | 10.10 | yes |
| table | table export real compact | 58.90 | 15.70 | 0.27 | 8.79 | 15.58 | 3.11 | 10.10 | yes |
| table | table export real objects | 16.75 | 81.02 | 4.84 | 8.60 | 16.21 | 3.11 | 10.10 | yes |
| table | table export real ascii | 71.37 | 75.85 | 1.06 | 8.74 | 16.38 | 3.11 | 10.10 | yes |
| table | table export real record-length | 58.73 | 84.22 | 1.43 | 8.74 | 16.23 | 3.11 | 10.10 | yes |
| table | table export real virtual-fields | 66.09 | 54.85 | 0.83 | 8.80 | 15.95 | 3.11 | 10.10 | yes |
| table | table export real objects+compact+ascii | 61.59 | 100.65 | 1.63 | 8.76 | 15.89 | 3.11 | 10.10 | yes |
| table | table export real output file | 14.45 | 12.26 | 0.85 | 8.78 | 16.42 | 3.11 | 10.10 | yes |
| table | table export real output dir | 3.21 | 18.55 | 5.79 | 5.19 | 13.28 | 3.11 | 10.10 | yes |
| table | table export real parquet | 43.19 | 53.00 | 1.23 | 41.04 | 33.82 | 3.11 | 10.10 | yes |
| table | table export fixture default | 14.34 | 11.01 | 0.77 | 8.82 | 16.06 | 3.11 | 10.10 | yes |
| table | table catalog | 133.37 | 51.53 | 0.39 | 9.04 | 18.16 | 3.11 | 10.10 | yes |
| schema | schema generate | 17.02 | 13.87 | 0.81 | 6.82 | 14.59 | 3.11 | 10.10 | yes |
| build | build verify | 5.14 | 11.96 | 2.33 | 6.02 | 12.57 | 3.11 | 10.10 | yes |
| build | build download offline | 3.22 | 8.40 | 2.61 | 5.90 | 12.43 | 3.11 | 10.10 | yes |
| start | start | 2.88 | 10.69 | 3.72 | 5.88 | 15.54 | 3.11 | 10.10 | yes |
| item | item find | 5.85 | 34.67 | 5.93 | 7.71 | 15.25 | 3.11 | 10.10 | yes |
| item | item export wikitext | 33.51 | 30.61 | 0.91 | 7.99 | 16.57 | 3.11 | 10.10 | yes |
| item | item export lua | 28.33 | 17.70 | 0.62 | 8.00 | 16.79 | 3.11 | 10.10 | yes |
| item | item export png item+flask composition | 30.88 | 48.09 | 1.56 | 14.88 | 23.54 | 3.11 | 10.10 | yes |
| item | item export dds | 74.18 | 17.64 | 0.24 | 8.12 | 17.08 | 3.11 | 10.10 | yes |
| item | item export md5sum | 68.42 | 19.38 | 0.28 | 7.79 | 18.98 | 3.11 | 10.10 | yes |
| mod | mod export fixture | 22.47 | 16.60 | 0.74 | 7.83 | 16.12 | 3.11 | 10.10 | yes |
| mod | mod export lua | 43.59 | 13.34 | 0.31 | 7.96 | 15.68 | 3.11 | 10.10 | yes |
| passive | passive export fixture | 53.85 | 44.01 | 0.82 | 8.02 | 16.13 | 3.11 | 10.10 | yes |
| passive | passive export png alias+brotli | 65.50 | 72.08 | 1.10 | 14.70 | 22.78 | 3.11 | 10.10 | yes |
| mastery | mastery export fixture | 17.06 | 20.15 | 1.18 | 7.57 | 15.57 | 3.11 | 10.10 | yes |
| mastery | mastery export png alias+brotli | 30.78 | 19.81 | 0.64 | 14.41 | 22.68 | 3.11 | 10.10 | yes |
| ascendancy | ascendancy export | 18.03 | 29.24 | 1.62 | 7.36 | 15.75 | 3.11 | 10.10 | yes |
| area | area export | 53.49 | 11.19 | 0.21 | 8.06 | 15.68 | 3.11 | 10.10 | yes |
| monster | monster export | 62.82 | 11.58 | 0.18 | 7.95 | 15.94 | 3.11 | 10.10 | yes |
| map | map export series | 2.87 | 9.10 | 3.17 | 5.94 | 11.39 | 3.11 | 10.10 | yes |
| module | module export tags | 27.03 | 20.07 | 0.74 | 7.35 | 15.48 | 3.11 | 10.10 | yes |
| batch | batch export fixture | 2583.76 | 93.60 | 0.04 | 11.32 | 16.74 | 3.11 | 10.10 | yes |
| gem | gem find | 19.23 | 21.63 | 1.12 | 8.04 | 15.05 | 3.11 | 10.10 | yes |
| gem | gem check | 73.05 | 11.30 | 0.15 | 8.33 | 16.96 | 3.11 | 10.10 | yes |
| gem | gem export projection | 31.70 | 9.65 | 0.30 | 8.53 | 16.29 | 3.11 | 10.10 | yes |
| gem | gem inspect | 32.25 | 10.06 | 0.31 | 8.46 | 18.44 | 3.11 | 10.10 | yes |
| gem | gem package | 32.90 | 16.32 | 0.50 | 8.60 | 16.92 | 3.11 | 10.10 | yes |
| wiki | wiki compare native error | 8.65 | 10.35 | 1.20 | 5.97 | 12.28 | 3.11 | 10.10 | yes |
| wiki | wiki audit native error | 5.71 | 13.93 | 2.44 | 5.97 | 12.26 | 3.11 | 10.10 | yes |
| cli | reject repeated option | 4.10 | 13.47 | 3.28 | 5.77 | 11.96 | 3.11 | 10.10 | yes |
| route help | route help: start | 5.98 | 13.75 | 2.30 | 5.86 | 12.60 | 3.11 | 10.10 | yes |
| route help | route help: tui table | 6.00 | 16.30 | 2.72 | 5.87 | 12.95 | 3.11 | 10.10 | yes |
| route help | route help: config show | 4.75 | 12.48 | 2.63 | 5.79 | 11.89 | 3.11 | 10.10 | yes |
| route help | route help: config get | 5.67 | 20.87 | 3.68 | 5.88 | 11.91 | 3.11 | 10.10 | yes |
| route help | route help: config set | 5.46 | 16.46 | 3.02 | 5.80 | 11.82 | 3.11 | 10.10 | yes |
| route help | route help: config unset | 24.96 | 30.34 | 1.22 | 5.84 | 11.88 | 3.11 | 10.10 | yes |
| route help | route help: unique find | 10.54 | 23.28 | 2.21 | 5.84 | 12.01 | 3.11 | 10.10 | yes |
| route help | route help: unique export | 4.39 | 42.44 | 9.66 | 5.79 | 11.77 | 3.11 | 10.10 | yes |
| route help | route help: item find | 11.70 | 35.69 | 3.05 | 5.85 | 11.89 | 3.11 | 10.10 | yes |
| route help | route help: item export | 17.19 | 44.70 | 2.60 | 5.71 | 11.94 | 3.11 | 10.10 | yes |
| route help | route help: mod export | 8.88 | 39.15 | 4.41 | 5.81 | 12.83 | 3.11 | 10.10 | yes |
| route help | route help: passive export | 11.12 | 69.67 | 6.26 | 5.83 | 11.91 | 3.11 | 10.10 | yes |
| route help | route help: area export | 18.04 | 55.17 | 3.06 | 5.81 | 11.84 | 3.11 | 10.10 | yes |
| route help | route help: ascendancy export | 11.18 | 27.78 | 2.49 | 5.82 | 12.88 | 3.11 | 10.10 | yes |
| route help | route help: skill export | 8.93 | 23.73 | 2.66 | 5.80 | 13.04 | 3.11 | 10.10 | yes |
| route help | route help: monster export | 8.98 | 19.80 | 2.20 | 5.79 | 11.98 | 3.11 | 10.10 | yes |
| route help | route help: mastery export | 5.94 | 17.18 | 2.89 | 5.84 | 11.93 | 3.11 | 10.10 | yes |
| route help | route help: incursion export | 8.53 | 20.07 | 2.35 | 5.92 | 12.72 | 3.11 | 10.10 | yes |
| route help | route help: table find | 8.09 | 21.10 | 2.61 | 5.86 | 12.82 | 3.11 | 10.10 | yes |
| route help | route help: table export | 7.71 | 11.14 | 1.44 | 5.85 | 12.50 | 3.11 | 10.10 | yes |
| route help | route help: table catalog | 3.32 | 33.81 | 10.18 | 5.87 | 12.89 | 3.11 | 10.10 | yes |
| route help | route help: map export | 6.32 | 9.26 | 1.47 | 5.80 | 12.90 | 3.11 | 10.10 | yes |
| route help | route help: module export | 3.09 | 8.91 | 2.89 | 5.72 | 12.01 | 3.11 | 10.10 | yes |
| route help | route help: batch export | 6.39 | 9.73 | 1.52 | 5.72 | 12.73 | 3.11 | 10.10 | yes |
| route help | route help: gem find | 3.59 | 9.73 | 2.71 | 5.80 | 12.56 | 3.11 | 10.10 | yes |
| route help | route help: gem check | 5.76 | 16.44 | 2.85 | 5.82 | 12.44 | 3.11 | 10.10 | yes |
| route help | route help: gem inspect | 3.14 | 8.64 | 2.75 | 5.83 | 12.75 | 3.11 | 10.10 | yes |
| route help | route help: gem export | 2.79 | 7.71 | 2.76 | 5.80 | 12.58 | 3.11 | 10.10 | yes |
| route help | route help: gem package | 3.13 | 8.09 | 2.59 | 5.77 | 12.84 | 3.11 | 10.10 | yes |
| route help | route help: build download | 2.99 | 57.76 | 19.33 | 5.86 | 12.68 | 3.11 | 10.10 | yes |
| route help | route help: build verify | 26.54 | 47.51 | 1.79 | 5.85 | 12.81 | 3.11 | 10.10 | yes |
| route help | route help: schema generate | 18.06 | 66.75 | 3.70 | 5.76 | 11.93 | 3.11 | 10.10 | yes |
| route help | route help: wiki compare | 16.19 | 35.53 | 2.19 | 5.79 | 12.16 | 3.11 | 10.10 | yes |
| route help | route help: wiki review | 11.13 | 29.05 | 2.61 | 5.78 | 11.96 | 3.11 | 10.10 | yes |
| route help | route help: wiki publish | 7.37 | 34.79 | 4.72 | 5.75 | 12.00 | 3.11 | 10.10 | yes |
| route help | route help: wiki verify | 14.67 | 33.03 | 2.25 | 5.77 | 11.98 | 3.11 | 10.10 | yes |
| route help | route help: wiki login | 11.01 | 23.93 | 2.17 | 5.76 | 11.82 | 3.11 | 10.10 | yes |
| route help | route help: wiki audit | 19.83 | 32.98 | 1.66 | 5.75 | 11.87 | 3.11 | 10.10 | yes |
| route help | route help: site export | 17.31 | 34.25 | 1.98 | 5.82 | 11.86 | 3.11 | 10.10 | yes |
| cli | completion bash | 12.42 | 51.24 | 4.13 | 5.86 | 11.86 | 3.11 | 10.10 | yes |
| cli | completion zsh | 19.50 | 46.79 | 2.40 | 5.95 | 11.93 | 3.11 | 10.10 | yes |
| cli | completion fish | 27.57 | 65.02 | 2.36 | 5.97 | 11.95 | 3.11 | 10.10 | yes |
| cli | completion powershell | 24.13 | 60.47 | 2.51 | 6.00 | 11.99 | 3.11 | 10.10 | yes |

Timed equal-output cases: **97**.

### Verdict

Blood is faster in **71/97** equal-output cases and Goose is faster in **26/97**.
The median Goose/Blood ratio is **2.20x** and the geometric mean is **1.61x**;
excluding startup-dominated `route help` cases the geometric mean is **1.10x**.
Blood wins mainly on startup, pure CLI/help/diagnostic routes and several table exports;
Goose wins on batch export, area/gem/mod export and passive PNG artwork.

Biggest Blood wins: route help: build download (19.33x), route help: table catalog (10.18x), route help: unique export (9.66x).
Biggest Goose wins: batch export fixture (0.04x), gem check (0.15x), monster export (0.18x).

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
| Test lines | 15421 | 14245 | 1.08x |

### Build, check, test and lint

| Metric | Blood | Goose | Ratio / note |
|---|---:|---:|---|
| release build (Blood warm cache) | 3.24 s | 181.37 s | G/B 56.03x; Blood: ok (rc 0); Goose: ok (rc 0) |
| check | 0.05 s | 24.29 s | G/B 467.10x; Blood: ok (rc 0); Goose: ok (rc 0); main package + format check; full 148-suite make check sweep not measured |
| test suite | 85.71 s | >= 900.04 s (not completed) | Blood: ok listed=0 picked=641 executed=641 passed=641 failed=0 skipped=0 refused=0; Goose: stopped after 900 s; no suite summary (see .cache/benchmark/goose_test.log) |
| lint | 0.02 s | 11.46 s | G/B 674.00x; Blood: ok: 0 lint findings; Goose: ok (rc 0); linter build + lint run |

Command notes from the systems run:

Blood removes only the output binary before rebuilding, so its compiler cache is warm;
Goose removes `.cache/goose/home/build` and therefore builds from cold. Test verdict
caching is disabled for Blood because the Arrow library exceeds the cache size limit.

- **build**: Blood `rm -f blood/pypoe_blood; cd blood && ../tools/blood/blood build --release`; Goose `rm -rf .cache/goose/home/build .cache/goose/pypoe; tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`.
- **check**: Blood `cd blood && ../tools/blood/blood check --all-errors`; Goose `tools/goose-toolchain/goose check goose/main.goose --offline; tools/goose-toolchain/goose format --check goose tools/analysis`.
- **test**: Blood `cd blood && ../tools/blood/blood test`; Goose `bash tools/ci/goose-tests.sh`.
- **lint**: Blood `cd blood && ../tools/blood/blood lint --format=compact`; Goose `tools/goose-toolchain/goose build tools/vendor/goose-lint/main.goose --offline -o .cache/goose/goose-lint; .cache/goose/goose-lint --deny-warnings goose`.

Raw results are in `.cache/benchmark/results.json` and `.cache/benchmark/systems.json`.
