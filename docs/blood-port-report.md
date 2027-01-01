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
| `cd blood && ../tools/blood/blood test` | **638 picked, 638 passed, 0 failed, 0 skipped, 0 refused** |
| `cd blood && ../tools/blood/blood build --release` | ok; `blood/pypoe_blood` is 3,537,448 bytes |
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

The Blood tree has **251 production `.blood` files (50,690 physical lines)**
and **187 test files (15,257 physical lines, 638 `test` blocks)** across:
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
**251 production files / 50,690 lines**, **187 test files / 15,257 lines**,
**638 test blocks**.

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
| `root` | 75 | 18,522 | 86 | 6,428 | 295 |
| `selection` | 1 | 58 | 1 | 116 | 4 |
| `source` | 1 | 743 | 1 | 199 | 6 |
| `storage` | 5 | 900 | 1 | 260 | 8 |
| `support` | 1 | 32 | 1 | 38 | 2 |
| `tables` | 3 | 1,117 | 2 | 519 | 15 |
| **Total** | **251** | **50,690** | **187** | **15,257** | **638** |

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
- `blood test` runs **638 tests**, all passing, with 0 refused and 0 skipped.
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
  one path for candidate paths, table loading, column/linked/list access,
  draft publication and artwork/checksum/PNG export; compatibility wrappers
  remain only where external root files call them.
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
`python3 tools/blood/benchmark.py --write docs/blood-vs-goose-benchmark.md`.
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
- Startup: warm best-of-5 wall time for `--version`; Blood **1.79 ms**, Goose **6.15 ms**.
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
| cli | version | 1.79 | 6.44 | 3.59 | 5.84 | 12.58 | 1.79 | 6.15 | yes |
| cli | help | 1.70 | 6.09 | 3.57 | 5.84 | 12.02 | 1.79 | 6.15 | yes |
| cli | config show | 1.84 | 6.57 | 3.58 | 6.13 | 13.46 | 1.79 | 6.15 | yes |
| cli | config get language | 2.10 | 7.40 | 3.52 | 6.07 | 13.36 | 1.79 | 6.15 | yes |
| cli | config set | 16.26 | 17.63 | 1.08 | 6.15 | 13.96 | 1.79 | 6.15 | yes |
| cli | config unset | 2.55 | 10.72 | 4.20 | 6.08 | 13.39 | 1.79 | 6.15 | yes |
| unique | unique find | 16.57 | 11.81 | 0.71 | 10.34 | 16.87 | 1.79 | 6.15 | yes |
| unique | unique export lua | 21.63 | 15.22 | 0.70 | 10.50 | 17.55 | 1.79 | 6.15 | yes |
| unique | unique export wikitext | 20.45 | 13.32 | 0.65 | 10.59 | 17.37 | 1.79 | 6.15 | yes |
| table | table find real | 7.61 | 9.24 | 1.21 | 6.86 | 13.92 | 1.79 | 6.15 | yes |
| table | table find all real | 8.28 | 13.40 | 1.62 | 6.71 | 13.85 | 1.79 | 6.15 | yes |
| table | table find missing | 7.13 | 9.90 | 1.39 | 6.70 | 14.12 | 1.79 | 6.15 | yes |
| table | table export real default | 9.98 | 15.89 | 1.59 | 8.82 | 16.20 | 1.79 | 6.15 | yes |
| table | table export real compact | 9.11 | 13.65 | 1.50 | 8.75 | 16.25 | 1.79 | 6.15 | yes |
| table | table export real objects | 14.91 | 17.05 | 1.14 | 8.79 | 16.17 | 1.79 | 6.15 | yes |
| table | table export real ascii | 11.35 | 26.64 | 2.35 | 8.71 | 15.89 | 1.79 | 6.15 | yes |
| table | table export real record-length | 12.36 | 12.31 | 1.00 | 8.82 | 15.55 | 1.79 | 6.15 | yes |
| table | table export real virtual-fields | 10.62 | 11.80 | 1.11 | 8.89 | 16.32 | 1.79 | 6.15 | yes |
| table | table export real objects+compact+ascii | 8.30 | 9.32 | 1.12 | 8.73 | 16.23 | 1.79 | 6.15 | yes |
| table | table export real output file | 9.92 | 8.68 | 0.88 | 8.70 | 15.73 | 1.79 | 6.15 | yes |
| table | table export real output dir | 1.82 | 7.41 | 4.08 | 5.13 | 12.92 | 1.79 | 6.15 | yes |
| table | table export real parquet | 17.37 | 18.70 | 1.08 | 41.30 | 33.51 | 1.79 | 6.15 | yes |
| table | table export fixture default | 16.87 | 9.91 | 0.59 | 8.71 | 15.80 | 1.79 | 6.15 | yes |
| table | table catalog | 80.79 | 18.13 | 0.22 | 9.04 | 18.18 | 1.79 | 6.15 | yes |
| schema | schema generate | 7.54 | 9.27 | 1.23 | 6.82 | 14.69 | 1.79 | 6.15 | yes |
| build | build verify | 2.45 | 8.61 | 3.52 | 6.11 | 12.75 | 1.79 | 6.15 | yes |
| build | build download offline | 2.61 | 8.47 | 3.24 | 6.01 | 12.19 | 1.79 | 6.15 | yes |
| start | start | 2.46 | 11.47 | 4.66 | 6.05 | 15.66 | 1.79 | 6.15 | yes |
| item | item find | 5.99 | 11.79 | 1.97 | 7.65 | 15.49 | 1.79 | 6.15 | yes |
| item | item export wikitext | 22.01 | 17.21 | 0.78 | 7.89 | 16.71 | 1.79 | 6.15 | yes |
| item | item export lua | 24.72 | 17.45 | 0.71 | 8.03 | 16.61 | 1.79 | 6.15 | yes |
| item | item export png item+flask composition | 25.30 | 29.81 | 1.18 | 14.78 | 23.74 | 1.79 | 6.15 | yes |
| item | item export dds | 26.89 | 21.61 | 0.80 | 8.12 | 17.13 | 1.79 | 6.15 | yes |
| item | item export md5sum | 34.13 | 17.29 | 0.51 | 7.92 | 21.08 | 1.79 | 6.15 | yes |
| mod | mod export fixture | 40.70 | 12.99 | 0.32 | 8.03 | 16.32 | 1.79 | 6.15 | yes |
| mod | mod export lua | 42.43 | 20.48 | 0.48 | 8.07 | 16.14 | 1.79 | 6.15 | yes |
| passive | passive export fixture | 25.10 | 20.10 | 0.80 | 7.89 | 16.12 | 1.79 | 6.15 | yes |
| passive | passive export png alias+brotli | 33.91 | 30.35 | 0.89 | 14.57 | 22.65 | 1.79 | 6.15 | yes |
| mastery | mastery export fixture | 12.90 | 15.28 | 1.18 | 7.58 | 15.55 | 1.79 | 6.15 | yes |
| mastery | mastery export png alias+brotli | 19.56 | 28.85 | 1.47 | 14.59 | 22.60 | 1.79 | 6.15 | yes |
| ascendancy | ascendancy export | 8.58 | 10.59 | 1.23 | 7.43 | 15.21 | 1.79 | 6.15 | yes |
| area | area export | 57.11 | 14.80 | 0.26 | 8.02 | 15.52 | 1.79 | 6.15 | yes |
| monster | monster export | 42.23 | 10.93 | 0.26 | 8.04 | 15.82 | 1.79 | 6.15 | yes |
| map | map export series | 2.79 | 10.68 | 3.82 | 6.05 | 12.34 | 1.79 | 6.15 | yes |
| module | module export tags | 17.51 | 14.78 | 0.84 | 7.45 | 15.07 | 1.79 | 6.15 | yes |
| batch | batch export fixture | 2023.24 | 122.74 | 0.06 | 11.29 | 16.62 | 1.79 | 6.15 | yes |
| gem | gem find | 8.51 | 10.49 | 1.23 | 8.07 | 15.04 | 1.79 | 6.15 | yes |
| gem | gem check | 30.98 | 11.21 | 0.36 | 8.37 | 16.69 | 1.79 | 6.15 | yes |
| gem | gem export projection | 32.70 | 10.59 | 0.32 | 8.60 | 16.23 | 1.79 | 6.15 | yes |
| gem | gem inspect | 36.96 | 13.93 | 0.38 | 8.40 | 18.15 | 1.79 | 6.15 | yes |
| gem | gem package | 47.50 | 11.46 | 0.24 | 8.54 | 16.97 | 1.79 | 6.15 | yes |
| wiki | wiki compare native error | 3.16 | 7.79 | 2.47 | 6.17 | 12.03 | 1.79 | 6.15 | yes |
| wiki | wiki audit native error | 2.99 | 9.23 | 3.08 | 5.88 | 12.25 | 1.79 | 6.15 | yes |
| cli | reject repeated option | 2.94 | 9.27 | 3.16 | 5.82 | 12.01 | 1.79 | 6.15 | yes |
| route help | route help: start | 4.58 | 8.11 | 1.77 | 5.80 | 12.42 | 1.79 | 6.15 | yes |
| route help | route help: tui table | 3.12 | 8.10 | 2.60 | 5.92 | 12.92 | 1.79 | 6.15 | yes |
| route help | route help: config show | 4.09 | 17.45 | 4.26 | 5.84 | 12.03 | 1.79 | 6.15 | yes |
| route help | route help: config get | 4.17 | 11.17 | 2.68 | 5.82 | 11.96 | 1.79 | 6.15 | yes |
| route help | route help: config set | 3.49 | 8.38 | 2.40 | 5.99 | 11.86 | 1.79 | 6.15 | yes |
| route help | route help: config unset | 3.32 | 10.55 | 3.18 | 5.78 | 11.98 | 1.79 | 6.15 | yes |
| route help | route help: unique find | 3.44 | 8.39 | 2.44 | 5.87 | 11.94 | 1.79 | 6.15 | yes |
| route help | route help: unique export | 1.82 | 6.34 | 3.49 | 5.96 | 11.88 | 1.79 | 6.15 | yes |
| route help | route help: item find | 2.53 | 7.98 | 3.15 | 5.94 | 11.77 | 1.79 | 6.15 | yes |
| route help | route help: item export | 1.85 | 6.37 | 3.45 | 5.89 | 11.84 | 1.79 | 6.15 | yes |
| route help | route help: mod export | 2.01 | 9.08 | 4.52 | 5.92 | 12.80 | 1.79 | 6.15 | yes |
| route help | route help: passive export | 2.08 | 6.68 | 3.21 | 5.87 | 11.98 | 1.79 | 6.15 | yes |
| route help | route help: area export | 2.17 | 7.34 | 3.38 | 5.80 | 11.99 | 1.79 | 6.15 | yes |
| route help | route help: ascendancy export | 3.26 | 8.89 | 2.73 | 5.89 | 12.97 | 1.79 | 6.15 | yes |
| route help | route help: skill export | 2.79 | 8.05 | 2.89 | 5.86 | 13.00 | 1.79 | 6.15 | yes |
| route help | route help: monster export | 2.09 | 6.81 | 3.26 | 5.77 | 11.80 | 1.79 | 6.15 | yes |
| route help | route help: mastery export | 2.74 | 8.31 | 3.03 | 5.90 | 11.89 | 1.79 | 6.15 | yes |
| route help | route help: incursion export | 2.54 | 12.10 | 4.76 | 5.84 | 12.54 | 1.79 | 6.15 | yes |
| route help | route help: table find | 3.27 | 7.44 | 2.28 | 5.86 | 14.73 | 1.79 | 6.15 | yes |
| route help | route help: table export | 2.22 | 7.69 | 3.46 | 5.90 | 12.69 | 1.79 | 6.15 | yes |
| route help | route help: table catalog | 2.56 | 9.28 | 3.62 | 5.96 | 12.85 | 1.79 | 6.15 | yes |
| route help | route help: map export | 2.77 | 8.90 | 3.22 | 5.81 | 12.55 | 1.79 | 6.15 | yes |
| route help | route help: module export | 2.57 | 8.17 | 3.19 | 5.77 | 11.96 | 1.79 | 6.15 | yes |
| route help | route help: batch export | 3.04 | 7.23 | 2.38 | 5.86 | 12.22 | 1.79 | 6.15 | yes |
| route help | route help: gem find | 2.28 | 9.57 | 4.20 | 5.83 | 12.40 | 1.79 | 6.15 | yes |
| route help | route help: gem check | 2.53 | 9.17 | 3.63 | 5.75 | 12.52 | 1.79 | 6.15 | yes |
| route help | route help: gem inspect | 2.24 | 9.28 | 4.15 | 5.89 | 12.57 | 1.79 | 6.15 | yes |
| route help | route help: gem export | 2.11 | 7.58 | 3.59 | 5.92 | 12.85 | 1.79 | 6.15 | yes |
| route help | route help: gem package | 2.16 | 6.78 | 3.14 | 5.82 | 12.80 | 1.79 | 6.15 | yes |
| route help | route help: build download | 2.23 | 11.80 | 5.29 | 5.88 | 12.88 | 1.79 | 6.15 | yes |
| route help | route help: build verify | 1.95 | 9.36 | 4.80 | 5.82 | 12.58 | 1.79 | 6.15 | yes |
| route help | route help: schema generate | 2.32 | 7.28 | 3.14 | 5.89 | 11.99 | 1.79 | 6.15 | yes |
| route help | route help: wiki compare | 2.46 | 6.85 | 2.79 | 5.87 | 12.07 | 1.79 | 6.15 | yes |
| route help | route help: wiki review | 2.14 | 6.61 | 3.10 | 5.89 | 11.82 | 1.79 | 6.15 | yes |
| route help | route help: wiki publish | 2.14 | 6.41 | 3.00 | 5.92 | 12.00 | 1.79 | 6.15 | yes |
| route help | route help: wiki verify | 3.30 | 8.21 | 2.48 | 5.95 | 11.86 | 1.79 | 6.15 | yes |
| route help | route help: wiki login | 2.48 | 10.59 | 4.27 | 5.86 | 12.01 | 1.79 | 6.15 | yes |
| route help | route help: wiki audit | 5.85 | 12.86 | 2.20 | 5.82 | 11.91 | 1.79 | 6.15 | yes |
| route help | route help: site export | 3.26 | 10.20 | 3.13 | 5.89 | 13.62 | 1.79 | 6.15 | yes |
| cli | completion bash | 2.55 | 10.06 | 3.95 | 5.95 | 12.04 | 1.79 | 6.15 | yes |
| cli | completion zsh | 4.44 | 11.35 | 2.55 | 5.95 | 11.91 | 1.79 | 6.15 | yes |
| cli | completion fish | 2.75 | 7.44 | 2.70 | 6.01 | 11.99 | 1.79 | 6.15 | yes |
| cli | completion powershell | 2.36 | 9.31 | 3.95 | 6.06 | 12.06 | 1.79 | 6.15 | yes |

Timed equal-output cases: **97**.

### Verdict

Blood is faster in **74/97** equal-output cases and Goose is faster in **23/97**.
The median Goose/Blood ratio is **2.48x** and the geometric mean is **1.75x**;
excluding startup-dominated `route help` cases the geometric mean is **1.17x**.
Blood wins mainly on startup, pure CLI/help/diagnostic routes and several table exports;
Goose wins on batch export, area/gem/mod export and passive PNG artwork.

Biggest Blood wins: route help: build download (5.29x), route help: build verify (4.80x), route help: incursion export (4.76x).
Biggest Goose wins: batch export fixture (0.06x), table catalog (0.22x), gem package (0.24x).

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
| Production files | 251 | 303 | 0.83x |
| Production lines | 50767 | 50907 | 1.00x |
| Production tokens | 576241 | 823231 | 0.70x |
| Test files | 187 | 148 | 1.26x |
| Test lines | 15329 | 14245 | 1.08x |

### Build, check, test and lint

| Metric | Blood | Goose | Ratio / note |
|---|---:|---:|---|
| clean release build | 0.76 s | 181.37 s | G/B 238.64x; Blood: ok (rc 0); Goose: ok (rc 0) |
| check | 0.01 s | 24.29 s | G/B 1619.27x; Blood: ok (rc 0); Goose: ok (rc 0); main package + format check; full 148-suite make check sweep not measured |
| test suite | 16.03 s | >= 900.04 s (not completed) | Blood: ok listed=0 picked=638 executed=638 passed=638 failed=0 skipped=0 refused=0; Goose: stopped after 900 s; no suite summary (see .cache/benchmark/goose_test.log) |
| lint | 0.02 s | 11.46 s | G/B 716.12x; Blood: ok: 0 lint findings; Goose: ok (rc 0); linter build + lint run |

Command notes from the systems run:

Blood removes only the output binary before rebuilding, so its compiler cache is warm;
Goose removes `.cache/goose/home/build` and therefore builds from cold. Test verdict
caching is disabled for Blood because the Arrow library exceeds the cache size limit.

- **build**: Blood `rm -f blood/pypoe_blood; cd blood && ../tools/blood/blood build --release`; Goose `rm -rf .cache/goose/home/build .cache/goose/pypoe; tools/goose-toolchain/goose build goose/main.goose --offline -o .cache/goose/pypoe`.
- **check**: Blood `cd blood && ../tools/blood/blood check --all-errors`; Goose `tools/goose-toolchain/goose check goose/main.goose --offline; tools/goose-toolchain/goose format --check goose tools/analysis`.
- **test**: Blood `cd blood && ../tools/blood/blood test`; Goose `bash tools/ci/goose-tests.sh`.
- **lint**: Blood `cd blood && ../tools/blood/blood lint --format=compact`; Goose `tools/goose-toolchain/goose build tools/vendor/goose-lint/main.goose --offline -o .cache/goose/goose-lint; .cache/goose/goose-lint --deny-warnings goose`.

Raw results are in `.cache/benchmark/results.json` and `.cache/benchmark/systems.json`.
