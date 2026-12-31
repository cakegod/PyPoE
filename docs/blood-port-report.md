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

Run on 2026-12-31 from the shared VM on the final integrated tree:

| Command | Result |
|---|---|
| `cd blood && ../tools/blood/blood check --all-errors` | `ok: check` |
| `cd blood && ../tools/blood/blood test` | **631 picked, 631 passed, 0 failed, 0 skipped, 0 refused** |
| `cd blood && ../tools/blood/blood build --release` | ok; `blood/pypoe_blood` is 3,508,776 bytes |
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

The Blood tree has **251 production `.blood` files (50,273 physical lines)**
and **186 test files (14,883 physical lines, 631 `test` blocks)** across:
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
**251 production files / 50,273 lines**, **186 test files / 14,883 lines**,
**631 test blocks**.

| Area | Prod files | Prod lines | Test files | Test lines | Tests |
|---|---:|---:|---:|---:|---:|
| `(top-level)` | 3 | 389 | 1 | 134 | 2 |
| `areas` | 1 | 842 | 1 | 87 | 2 |
| `bench` | 17 | 1,920 | 1 | 286 | 15 |
| `browser` | 1 | 106 | 1 | 24 | 2 |
| `formats` | 9 | 1,847 | 9 | 1,025 | 42 |
| `game` | 12 | 3,077 | 6 | 1,300 | 42 |
| `gems` | 18 | 4,314 | 2 | 663 | 24 |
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
| `root` | 75 | 18,366 | 85 | 6,190 | 290 |
| `selection` | 1 | 58 | 1 | 116 | 4 |
| `source` | 1 | 743 | 1 | 199 | 6 |
| `storage` | 5 | 900 | 1 | 260 | 8 |
| `support` | 1 | 32 | 1 | 38 | 2 |
| `tables` | 3 | 1,117 | 2 | 519 | 15 |
| **Total** | **251** | **50,273** | **186** | **14,883** | **631** |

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
- `blood test` runs **631 tests**, all passing, with 0 refused and 0 skipped.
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
  `root/cli_support.blood`. Some bulk-driver-specific helpers remain
  duplicated between `cli_item.blood` (`ci_*`) and `cli_mod_passive.blood`
  (`cmp_*`); they have not yet been collapsed into one path.
- **Remaining design debt.** `routes_parse` still owns both option parsing and
  some CLI-wide helpers; bulk driver code carries data-specific projection
  helpers; `root/cli_item.blood` is still large (1,288 lines). There are no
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
  `compare-goose.py`, `differential.py`, `differential_real.py`, `mapping.py`, `README.md`.
- **Docs**: `docs/blood-port-report.md` (this report),
  `docs/blood-test-mapping.md` (generated 148-suite mapping),
  `docs/blood-goose-parity.md` (generated table parity),
  `docs/blood-goose-matrix.md` (Goose self-matrix),
  `docs/blood-cli-parity.md` (CLI evidence),
  `docs/blood-differential.md` (Blood vs Goose vs Python cases),
  `docs/blood-real-differential.md` (real game-data differential),
  `docs/blood-tools-parity.md` (tools/docs inventory and disposition).
- **Tools/docs scope**: `docs/blood-tools-parity.md` maps all 198 tool files
  and 35 docs: Blood-specific tools under `tools/blood/`, shared/inherited
  Goose tooling (CI scripts, `goose-analyze`, benchmark/release/wiki Python
  tools, vendored lint tree) retained as-is, and 27 inherited Goose docs. Goose
  shared tools and docs are not rewritten in Blood; the remaining gap is stated
  there explicitly.

## 9. Open items and what is needed from Fábio

1. **OS subprocess batch workers.** Batch families are isolated in-process
   with transactional staging and atomic promote; true OS subprocess
   isolation is not implemented (`std.sys.Process`/worker protocol). Module
   and batch fixture output matches Goose, including 532 pages plus
   `pages.jsonl` and `pages.stream`.
2. **Gem depth.** Empty `tags`/`gem_tags`, equipment restrictions,
   static/level progression rows, missing-description review and package
   `ItemVisualIdentity` handling now match Goose on the differential fixture.
   Command-gem `ArchiveCommand` effect capture and automatic
   `fetch_manifest_sha256` remain incomplete; `gem package` stays local-index
   only and does not download uncached bundles.
3. **Artwork and PoE 2 skill variants.** Item/passive/mastery PNG
   composition (`art_crop_top_left`, `art_flask`, `artwork_png`,
   `--image-format png`) is ported and requires the MagickWand environment
   when running the release binary directly. DDS alias and brotli resolution
   for passive/mastery/item PNG remain unported. Skill PoE 2 fallbacks are
   added; proving every PoE 2 schema variant needs real PoE 2 data.
4. **Driver duplication.** `cli_item.blood` (`ci_*`) and
   `cli_mod_passive.blood` (`cmp_*`) still have separate option/loading/
   publishing helper stacks; collapse them into one shared path.
5. **Full real game-data route parity.** The largest real dataset in the repo
   is a single extracted PoE 1 `ItemClasses.datc64` (17 real cases, all
   Blood=Goose). Full route-level real-data parity needs either all real
   `Data/*.datc64` for one PoE 1 patch or a real PoE 2 folder with
   `Bundles2/_.index.bin`, its `.bundle.bin` files and the matching patch.
   `goose/tests/fixtures/replay/files.b64` is synthetic and not a substitute.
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
   further splitting is optional cleanup, not a behavior gap.
