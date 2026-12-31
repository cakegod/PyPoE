# Blood port report

Branch: `refactor/blood`, created from `refactor/goose` at `0b6d8ae7`.
Blood toolchain: `0.0.28 (#de7e0ab5)`, Clang `18.1.3 (ubuntu1)` and lld 18,
unpacked without root under `.cache/blood-toolchain/` by
`tools/blood/setup-toolchain.sh`. That script also unpacks the FFI development
and runtime packages, ImageMagick runtime, Arrow/Parquet 16.1.0 and builds
`blood/ffi/lib/libpypoe_codec.a`, `blood/ffi/lib/libpypoe_tables.a` and the
Arrow plugin `blood/ffi/lib/pypoe_parquet.so`.
Goose comparison toolchain: prebuilt Goose `v2026.6` plus Ubuntu 24.04
development headers (`libicu-dev`, libevent, libcurl, OpenSSL, PCRE2, Brotli)
and pyooz Kraken sources, unpacked without root under `.cache/goose-toolchain/`
by `tools/goose-toolchain/setup-toolchain.sh`.
Python oracle: 3.15.3 in `.venv`.

Data files in `blood/data/` are byte-identical copies of the 24 Goose data files.

Verification block for this report (run on 2026-12-31 from the shared VM after
the gem/bulk-driver/Kraken/relocation/test-depth wave):

| Command | Result |
|---|---|
| `cd blood && ../tools/blood/blood check` | `ok: check`; 0.015 s |
| `cd blood && ../tools/blood/blood test` | **574 picked, 574 passed, 0 failed, 0 skipped, 0 refused**; 10.725 s |
| `cd blood && ../tools/blood/blood build --release` | ok; 1.014 s; `blood/pypoe_blood` is 3,156,520 bytes |
| `cd blood && ../tools/blood/blood lint` | exits **0**; **0 warnings**; 2,833 advice findings; 1.298 s |
| `python3 tools/blood/mapping.py --check` | **148 total, 148 mapped, 0 missing** |
| `python3 tools/blood/compare-goose.py` | **Result: PASS** (9 valid export cases + 2 find cases) |
| `python3 tools/blood/parity.py` | **RESULT PASS** (missing-data-dir cases compare Blood with Goose directly; the Python wording difference is documented) |
| Goose self-matrix (`docs/blood-goose-matrix.md`) | **133 Goose suites passed, 7 failed, 8 compile/link failed** out of 148, with `--native --permissive --allow-skipped`. **This tests Goose itself in this VM; it is not a Blood-vs-Goose differential matrix.** |

Note: `blood test --release` was not re-run in this verification pass; the
debug run above is the current 574-test result.

CLI probes on the release binary:

| Command | Observed |
|---|---|
| `blood --help` | exit 0, exact Goose/Python help text (1,945 bytes) |
| `blood table find ItemClasses.dat --game 1` | exit 0, `ItemClasses.dat` |
| `blood table catalog --help` | exit 0, exact help text |
| `blood wiki compare --live` | exit 1, `Error: pypoe wiki compare is unavailable in this native build.` (same as Goose native) |
| `blood build download --patch 1.0.0` | exit 1, network-download unavailable message matching Goose native behavior |

## Verdict first

**Every Goose area now has a Blood port, the Blood package is green, and the
CLI routes every command in the checked-in command index. The gem pipeline is
now real instead of empty. Full behavioral parity with `refactor/goose` is
still not reached.** The Blood tree has **242 production `.blood` files
(46,565 physical lines)** and **182 test files (13,555 physical lines, 574
`test` blocks)** across all areas: `formats`, `game`, `storage`, `tables`, the
root modules and CLI, `maintainer`, `profiling`, `gems`, `release`,
`knowledge`, `bench`, `passives`, `modifiers`, `areas`, `source`,
`patch_report`, `maps`, `monsters`, `incursion`, `browser`, `selection` and
`support`.

Verified strengths:

- All 148 Goose `*.test.goose` suites are mapped to at least one Blood test
  file, and all 574 Blood tests pass in the current debug run.
- Output parity on the fixture table slice is byte-identical across Python,
  Blood and the real Goose CLI for nine `table export` option combinations and
  two `table find` cases (`docs/blood-goose-parity.md`). `tools/blood/parity.py`
  passes all cases.
- Table export supports loose files, GGPK archives, bundle indexes with stored
  Ooz chunks, Parquet via Arrow/ZSTD, and shadow staging. The Blood Parquet file
  for `ItemClasses` is byte-identical to Goose (`10,443` bytes, SHA-256
  `bdfe0d52dba91e5737f234bbd3d1473eeaa34e67e564f37d17bd3c2b9b84b20f`).
- The gem pipeline has a real 30-table `GEM_TABLES` plan and real loading
  through storage/game tables; `gem check`, `gem inspect`, `gem export` and
  `gem package` now run through the loader and produce real drafts/manifests
  (with the projection and packaging limits listed below). `gem find` still
  uses the item discovery driver.
- C FFI is real: pyooz Kraken + Brotli (`pypoe_decode_block`), MagickWand +
  Pillow-compatible BC1/2/3 + bcdec BC7 texture decode and PNG encode, PCRE2
  regex, POSIX staging and a dlopen Arrow Parquet plugin. No caller-filled
  codec callback remains in the final paths. A real compressed Kraken RLE
  fixture (`8c 06 07 ff ff 41`) decodes to 262,144 `A`s in the Blood storage
  test, and corrupt/truncated streams are rejected.
- The CLI dispatcher wires every command in `blood/data/commands.tsv` into a
  route driver or an exact native-build error; there is no generic
  "not wired" placeholder left in the dispatcher. Route option parsing,
  aliases, completion, help, config, unique export, site export, table
  find/export, schema generation and 73 rejection cases match Goose/Python
  (`docs/blood-cli-parity.md`).
- Refinement types and model checking are used in real production and test
  code (section 6): `PatchVersion`, `Sha256Hex`, `SettingKey`, and a
  `verify.Model` profile-parser state-space check.
- `blood lint` exits 0 with zero warnings; 2,833 advice-level findings remain.

Known gaps:

- **CLI drivers are not all behavior-complete.** Bulk exporters (`item`, `mod`,
  `passive`, `mastery`, `area`, `monster`, `skill`, `incursion`, `map`,
  `module`, `batch`) execute real draft generation from loose/extracted DAT
  data through bundle-aware loaders, but several Goose paths remain partial:
  - item export has `.it` inheritance, PoE1 currency/outcome/soulcore/charm/
    waystone extensions, title rules and DDS/MD5SUM artwork, but outcome/
    soulcore/charm text is deterministic rather than CSD-rendered, PNG
    composition is missing, and map/batch row projections are not integrated;
  - mod/passive/mastery/skill have CSD stat rendering and skill quality
    projection, but quantifier rendering uses fallback labels, mastery/passive
    artwork/images-dir is missing, and not every PoE2 skill schema variant is
    ported;
  - map atlas works and module topics are expanded, but some topics/artwork
    and several batch families (`items`, `uniques`, `mods`, `passive`, `area`,
    etc.) still lack native batch adapters;
  - gem projection is basic fields/mechanics (no full CSD description/section
    rendering); `gem package` writes `gem.wiki` plus `manifest.json` for one
    gem and does not copy artwork.
- **Goose suite matrix:** 133 of 148 Goose suites pass under the Goose test
  framework; 7 fail (missing `lua5.1`, Goose test-framework invalid test names,
  and environment/expectation differences) and 8 fail to compile/link in the
  Goose harness itself (`docs/blood-goose-matrix.md`). It measures Goose
  behavior in this VM, not Blood output parity. Blood tests are not a
  line-for-line copy of every Goose assertion; 28 mapped Blood test files still
  have a single test block.
- **Design debt:** `blood/root/routes.blood` remains a ~1,500-line mixed-concern
  dispatcher (parsing, validation, unique/site/tui families), and the seven
  `root/cli_*.blood` drivers repeat option, table-loading and publishing
  helpers instead of sharing one layer.
- Prebuilt FFI libraries and `blood/pypoe_blood` are still tracked in Git.
  Parquet plugin discovery is now relocatable (`PYPOE_PARQUET_PLUGIN` or
  relative paths; `$ORIGIN` RUNPATH; setup script rewrites wrappers), but the
  binaries remain repository artifacts.

## 1. What `refactor/goose` contains

`refactor/goose` adds the Goose rewrite beside the Python original.

| Area | Files | Notes |
|---|---:|---|
| `goose/` source | 451 `.goose` | 65,152 lines: 50,907 production (including 43 helper files under test dirs), 14,245 in 148 `*.test.goose` suites |
| `goose/data/` | 19 | schema, tables, headers, commands, enums, rules, etc. |
| `goose/game/data/` + `goose/gems/*.tsv` | 5 | keywords, links, stat lookups, projectiles, summons |
| `goose/**/*.c`, `*.h` | 14 | C adapters: `fetch.c`, `files.c`, `fold.h`, `unicode.c`, `formats/wand.c`, `browser/browser.c`, `gems/gems.c`, `bench/measure.c`, `batchcheck/measure.c`, `selection/regex.c`, `source/{cache,cwd,digest}.c`, `tests/support/offline_cdn.c` |
| Goose test suites | 148 | `*.test.goose` files discovered by `goose-test` |
| Python original + tests | 276 + 175 files | kept as oracle; 82,732 production lines, 55,726 test lines |
| `tools/` | 182 Goose files | wrapper, `goose-test`, lint vendor tree, CI scripts, Python tools; the branch also has the Blood tools listed below |
| `docs/` | 27 Goose docs | guides, plans (`goose.md`, `goose-tests.md`), images; plus Blood evidence/report docs |
| `.agents/skills/goose/` | 18 | language skill and examples |

Goose test suites by owner: `tests` 65, `maintainer` 29, `profiling` 20,
`passives` 5, `formats` 4, `knowledge` 4, `release` 3, `maps` 3,
`modifiers` 3, `monsters` 3, `incursion` 2, and one each for `areas`,
`browser`, `game`, `patch_report`, `selection`, `storage`, `tables`.

Goose production lines by area (top-level modules; the totals above also
include test helper files):

| Area | Lines | Area | Lines |
|---|---:|---|---:|
| `goose/maintainer` | 11,485 | `goose/areas` | 762 |
| `goose/` root modules (56 files) | 9,424 | `goose/tables` | 618 |
| `goose/profiling` | 4,271 | `goose/modifiers` | 518 |
| `goose/gems` | 3,867 | `goose/patch_report` | 279 |
| `goose/bench` | 3,269 | `goose/maps` | 187 |
| `goose/knowledge` | 2,685 | `goose/batchcheck` | 181 |
| `goose/release` | 1,951 | `goose/monsters` | 129 |
| `goose/game` | 1,958 | `goose/browser` | 117 |
| `goose/formats` | 1,221 | `goose/incursion` | 81 |
| `goose/passives` | 847 | `goose/selection` | 46 |
| `goose/storage` | 735 | `goose/support` | 25 |
| `goose/source` | 670 | `goose/tests` helpers | 3,962 |

## 2. What the Blood branch mirrors

All Blood code is under `blood/` beside the untouched Python and Goose sources.
Counts are physical lines from the working tree; `*_tests.blood` files are
tests, all other `.blood` files (outside `data/`) are production code. There
are **242 production files / 46,565 lines**, **182 test files / 13,555 lines**,
and **574 test blocks**.

| Blood area | Production files | Production lines | Test files | Test lines | Test blocks | State |
|---|---:|---:|---:|---:|---:|---|
| `areas` | 1 | 845 | 1 | 88 | 2 | ported; CLI driver delegates to area exporters; art publishing partial |
| `bench` | 17 | 1,877 | 1 | 287 | 15 | ported; CLI orchestration partial |
| `browser` | 1 | 88 | 1 | 25 | 2 | ported; live catalogue assembly missing |
| `formats` | 9 | 1,776 | 9 | 1,015 | 41 | ported; real texture FFI (MagickWand + split DDS/BC codec) |
| `game` | 12 | 3,082 | 6 | 1,306 | 42 | ported; public CSD/stat wrappers added for drivers |
| `gems` | 18 | 2,247 | 2 | 484 | 21 | ported; real 30-table GEM_TABLES loader and catalogue; projection/package partial |
| `incursion` | 2 | 150 | 2 | 95 | 5 | ported; CLI room projection; artwork extraction missing |
| `knowledge` | 11 | 2,046 | 4 | 291 | 11 | ported; profile/derive/reason simplified |
| `maintainer` | 44 | 7,575 | 30 | 1,523 | 56 | ported; all 29 suites mapped; many entry points simplified |
| `maps` | 3 | 183 | 3 | 121 | 6 | ported; CLI series/atlas export; some artwork partial |
| `modifiers` | 3 | 423 | 3 | 185 | 7 | ported; CLI driver ports fields/slots/weights; CSD rendering via shared stat_lines |
| `monsters` | 1 | 319 | 3 | 139 | 5 | ported; CLI page export uses ported body; artwork partial |
| `package.blood` | 1 | 24 | 0 | 0 | 0 | package and FFI wiring |
| `passives` | 5 | 649 | 5 | 332 | 9 | ported; CLI drivers port PoE1/PoE2 pages and masteries; art partial |
| `patch_report` | 1 | 531 | 1 | 67 | 5 | ported |
| `profiling` | 30 | 2,439 | 20 | 701 | 40 | ported; parts simplified; all 20 suites now have 2 tests |
| `release` | 4 | 2,071 | 3 | 320 | 10 | ported; materialized mat table path reports neutral error |
| `root` + `main` + `cli` | 67 | 17,389 | 82 | 5,438 | 263 | modules and full CLI dispatcher wired; several drivers partial (below) |
| `selection` | 1 | 59 | 1 | 117 | 4 | ported; real PCRE2 FFI |
| `source` | 1 | 744 | 1 | 200 | 6 | ported; refined boundary types |
| `storage` | 5 | 905 | 1 | 261 | 8 | ported; Ooz/Kraken + Brotli FFI, bundle index, real Kraken RLE fixture test |
| `support` | 1 | 33 | 1 | 28 | 1 | ported |
| `tables` | 3 | 1,110 | 2 | 532 | 15 | ported; JSON/GGPK/bundle + Arrow Parquet + shadow staging + catalog |

### Wired and verified

- `formats`: UTF-16 helpers, paths, IDL, mat, passive graph, stat filters,
  JSON-like keyvalues, object stats, DDS header validation, texture decode and
  PNG32 encode.
- `game`: DAT layouts, cells, strings, languages, requirements, reader, index,
  stats, descriptions, links, mods, equipment numbers, passive rows, and
  public CSD/stat rendering helpers used by the CLI drivers.
- `storage`: safe/key handling, headers, GGPK lookup, loose fallback, Brotli,
  Ooz/Kraken/LZNA/BitKnit decode, bundle open/read, `_.index.bin` index loading,
  directory scan, `index_data`, `load`, `extract`. Unit tests cover GGPK
  records, a synthetic bundle index with a stored Ooz chunk, a real compressed
  Kraken RLE block (262,144 `A`s), and malformed Ooz/Kraken block rejection.
- `tables`: JSON table writer, JSON options, non-finite float handling, loose
  export, GGPK export, bundle export, `table find`, option/language/shadow
  validation, and Parquet export through the Arrow ZSTD writer with 16,384-row
  groups. Parquet output matches Goose bytes for `ItemClasses`.
- `gems`: `gems/tables.blood` ports the 30-table plan and candidate paths;
  `gem_table`/`gem_specs` load through loose or bundle-aware storage; gem
  archive/catalogue, progression, quality, stats, audit/sections and
  export/check/inspect/package paths are wired into the CLI. Tests synthesize
  DAT fixtures and exercise table plans, real export/all-export, and route-level
  check/export/inspect success.
- Shared CSD/stat rendering: `root/stat_lines.blood` loads stat-description CSD
  files, selects rules, renders stat text and builds quality stat pairs; mod,
  passive, mastery and skill drivers use it with fallback behavior when a
  description is missing.
- C FFI: `blood/ffi/pypoe_codec.cpp` plus vendored pyooz sources built into
  `libpypoe_codec.a`; `blood/ffi/texture_codec.c` handles MagickWand loading,
  PNG output and FFI entry points, while `blood/ffi/dds_codec.c` holds DDS/BC
  decoding (Pillow-compatible BC1/BC2/BC3 plus bcdec BC7); `blood/selection/regex.c`
  for PCRE2; `blood/ffi/table_io.cpp` provides POSIX staging and Arrow plugin
  loading. `StorageCodec`, `TextureCodec`, `SelectionRegex`, `TableIo` and
  `ParquetCodec` are typed `extern service`s.

### CLI routes

`blood/root/routes.blood` parses every command phrase in `blood/data/commands.tsv`
and dispatches to real drivers (`blood/root/cli_*.blood`) or the same
native-build error as Goose. `blood/root/main.blood` forwards `table find`,
`table export` and table help to `blood/cli.blood`, and all other routes to the
dispatcher.

| Routes | Observed state |
|---|---|
| `table find`, `table export` | Full fixture/loose data parity with Python and Goose; bundle/GGPK/Parquet/shadow support; `parity.py` and `compare-goose.py` pass |
| `table catalog` | Real catalog export from loose data; `--help` works; bundle/GGPK discovery not supported |
| `config show/get/set/unset`, `unique find/export`, `site export`, completion shells | Implemented and compared with Goose/Python; site export is the Python packaged kit; unique exports match Goose byte-for-byte |
| `build verify`, `build download` | `verify` checks a local cache; `download` reports the same network-unavailable message as Goose native (offline rejection matches) |
| `tui`, `tui table` | Non-interactive terminal check and exact guidance/error parity; browser UI is not built |
| `schema generate` | Local schema source generation ported with validation and output; `--upstream`/URL and `--offline` errors match Goose |
| `wiki login/compare/review/publish/verify/audit` | Match Goose's native-build error: `pypoe <command> is unavailable in this native build.` |
| `start` | Banner/menu and unique search path; full interactive guide selection is partial |
| `item find`, `gem find` | Discovery over loose/extracted DAT files only; `gem find` still uses the discovery driver, not the gem table loader; no bundle-backed discovery |
| `item export`, `ascendancy export` | Ascendancy close port; item export now includes `.it` inheritance, inherited tags/rarities/help/function fields, PoE1 currency/outcome/soulcore/charm/waystone extensions, title/quest-pair rules, components/inherent grants, and DDS/MD5SUM artwork. Outcome/soulcore/charm/stat text is deterministic, PNG composition is missing, and map/batch row projections are not integrated |
| `mod export`, `passive export`, `mastery export` | Real draft generation with CSD `stat_text` rendering, selection filters, review files and collision checks; quantifier lookup uses fallback labels; mastery/passive artwork/images-dir and some list fixtures missing |
| `area export`, `monster export`, `incursion export` | Real area/monster/incursion page export using ported helpers; incursion artwork extraction missing; area relies on helper-level exporters |
| `skill export` | Selection, header/mechanics, per-level/static CSD `stat_text` and quality stat fields from quality tables; not every PoE2 schema variant is ported |
| `map export`, `module export` | Map series/item export plus current-atlas export via `AtlasNode`/`AtlasRegions`; module topics expanded to tags/gemtags, keywords, legacy PoE1 packs, bestiary, monster stats/scaling/types, modern PoE2 packs, translated Heist/Pantheon/Mercenary, blight/delve/harvest and object-stats text fallback. Some artwork and module edge topics are still missing; translated modules use deterministic stat text |
| `batch export` | Batch frame/manifest plus `lua-*`/`lua *` module families, `lua-minimap`, PoE1 `map-series` and `atlas-nodes`; families such as `items`, `uniques`, `mods`, `passive`, `area` still have no native batch adapter |
| `gem check`, `gem inspect`, `gem export`, `gem package` | Real 30-table loader and catalogue; check/export/inspect/package run through real data, writing gem drafts/`gems.json`, inspection JSON and a package `gem.wiki` + `manifest.json`. Projection is basic fields/mechanics (no full CSD description/section rendering); package does not copy artwork |

### Ported but simplified or partial

These parts exist as typed Blood code with tests, but do not cover every Goose
behavior. Treat this list as the parity backlog.

- **Gems**: the table plan/loader/catalogue and command wiring are real, but
  the projection is simplified (basic fields/mechanics, no full CSD
  description/section rendering), `gem package` covers one gem and does not
  copy artwork, and `gem find` still goes through discovery. The ICU folding
  adapter is not connected; ASCII folding is used.
- **Item export**: outcome/soulcore/charm/stat text is deterministic; liquid
  emotion/harvest rich markup and PNG artwork composition are missing;
  map/batch row projections and local-draft title fallback are not integrated.
- **Mod/passive/mastery/skill**: CSD rendering exists but quantifiers use
  fallback labels instead of full lookup tables; mastery/passive artwork is
  missing; skill stat text uses the existing FloatStats/BaseResolvedValues
  path and not every PoE2 schema variant.
- **Map/module/batch**: atlas and many module topics are ported, but some
  topics/artwork and several batch families are absent; object-stats `.ot`
  parsing is a text fallback; translated modules do not use the full CSD
  translator.
- **Release**: `add_mat_table` reports a neutral error because the formats mat
  parser is not exposed to the release namespace; full bundle-index-backed
  client catalogue building is not wired.
- **Knowledge**: `profile`/`reason` paths are reduced, rule derivation covers
  limited clause shapes, and the manifest/store writer is minimal compared with
  the Goose 25-field manifest.
- **Maintainer**: many of the 44 modules expose contract-level helpers and
  validators rather than full end-to-end pipelines (for example observed
  comparison, wiki/comment scanning, provenance and retrieval paths). Tests
  added for the 29 maintainer suites assert contracts against the ported
  functions.
- **Profiling**: parts of the Datalog join, support/context gates, evidence and
  prose/mechanic audits are simplified.
- **Leaf areas**: map/monster/passive/modifier area export orchestration and
  batch/wiki writers are partly adapter-level; browser live catalogue assembly
  and incursion batch output are missing.
- **Bench**: several entry points are helper-level ports that delegate to
  available subcommands or validate inputs; full CLI loops are not wired.
- **Codec fixture depth**: the storage suite now has a real compressed Kraken
  RLE block test and corrupt-stream rejection; texture tests cover MagickWand
  raw DDS, compressed fixtures, PNG32 output and invalid destinations. Some
  Goose edge paths (other compressors and larger bundle layouts) are not
  exhaustively covered.
- **Build artifacts**: `blood/ffi/lib/*` and `blood/pypoe_blood` are tracked
  prebuilt artifacts. The Parquet plugin now discovers via
  `PYPOE_PARQUET_PLUGIN` or relative paths, `pypoe_parquet.so` uses an
  `$ORIGIN`-relative RUNPATH, `tools/blood/setup-toolchain.sh` rewrites the
  wrappers, and `libpypoe_tables.a` no longer contains `/workspace` paths.

### Production C/FFI files

| Goose C adapter | Blood counterpart |
|---|---|
| `source/cache.c`, `source/cwd.c`, `source/digest.c` | `source.blood` uses `std.sys.Fs`/`std.crypto`/`std.sys.Env` |
| `storage/storage.goose` Ooz source list + `codec.cpp` | `blood/ffi/pypoe_codec.cpp` + `libpypoe_codec.a` |
| `formats/wand.c` | `blood/ffi/texture_codec.c` + `blood/ffi/dds_codec.c` + `formats/texture.blood` (`TextureCodec`) |
| Goose Parquet export | `blood/ffi/table_io.cpp` + `libpypoe_tables.a` + `pypoe_parquet.so` (`TableIo`, `ParquetCodec`) |
| `selection/regex.c` | `blood/selection/regex.c` via `SelectionRegex` |
| `gems/gems.c` | not connected; ASCII fold placeholder |
| `fetch.c`, `files.c`, `fold.h`, `unicode.c`, `browser/browser.c`, `bench/measure.c`, `batchcheck/measure.c`, `tests/support/offline_cdn.c` | not ported as C; equivalent behavior is absent or replaced by standard library calls |

## 3. Tests: mapping and counts

The mapping table in `docs/blood-test-mapping.md` is generated by
`python3 tools/blood/mapping.py > docs/blood-test-mapping.md`. Every mapped
Blood test file starts with a `// Goose suite: goose/...test.goose` header. One
Blood file can cover more than one Goose suite when the suites share contracts.

### Verified results

Run from `blood/`:

- `../tools/blood/blood check` passes (`ok: check`).
- `../tools/blood/blood test` passes: **574 picked, 574 passed, 0 failed,
  0 skipped, 0 refused** (10.725 s).
- `../tools/blood/blood build --release` succeeds in 1.014 s;
  `blood/pypoe_blood` is 3,156,520 bytes.
- `../tools/blood/blood lint` exits **0** with **0 warnings** and 2,833
  advice-level findings (mostly `needless_clone`, `manual_for_else`,
  `unmarked_copy` and `bool_param_flag`).
- `python3 tools/blood/mapping.py --check` reports **148 total, 148 mapped,
  0 missing**.

Mapping summary:

- Goose `*.test.goose` suites: **148**.
- Suites with at least one mapped Blood test file: **148** (0 missing).
- Blood test files: 182; `test "..."` blocks: 574.
- Mapping by area (Blood files / tests): `goose/tests` 65 suites -> root
  tests; `maintainer` 29 suites -> 30 maintainer files / 56 tests; `profiling`
  20 suites -> 20 files / 40 tests; `passives` 5 files / 9 tests; `formats` 9
  files / 41 tests; `game` 6 files / 42 tests; `release` 3 files / 10 tests;
  `knowledge` 4 files / 11 tests; `gems` 2 files / 21 tests; plus all smaller
  areas (see the generated table for each suite and count).

Each mapped suite has at least one real contract test; the mapping does not
claim that every Goose assertion is mirrored. In this wave, 43 shallow mapped
test files (all 20 profiling suites, incursion/maps/passives suites and 20 root
suites) were strengthened from 43 to 88 tests. **28 mapped Blood test files
still have only one test block.**

### Test shape

- Tests use `test "..." { ... }` and real assertions against fixture data or
  synthesized DAT tables. Route-level tests in `root/route_driver_tests.blood`
  drive real handlers through `run_routes`, including success paths for schema,
  start, completion, table find/export/catalog, map, item, mod, passive,
  monster, ascendancy, module, area, skill, incursion and mastery on synthetic
  tables; `root/cli_*_tests.blood` and `root/gems/gem_pipeline_tests.blood`
  cover driver and gem-pipeline behavior.
- Fake layers are used where they fit: `std.sys.MemFs` in file-system tests and
  `std.sys.Host` for host authority; several tests provide `StorageCodec`,
  `TextureCodec`, `TableIo` or `ParquetCodec` directly to exercise real FFI.
- Thirteen property tests use `verify.property(seed:, trials:)` from
  `pkg/verify` (with shrinking and tape replay).
- Model checking is used in `root/model_tests.blood`: a `verify.Model` for
  profile parsing explores all 341 states reachable from sequences of up to
  four profile lines and checks error/path/language-precedence invariants; a
  second deliberately wrong model test is caught with a two-step witness.
- Refinement types are covered in `root/refinement_tests.blood`; CSD/quality
  rendering in `root/csd_stats_tests.blood`; gem table/loader/route success in
  `gems/gem_pipeline_tests.blood`; MagickWand/PNG in
  `formats/artwork_tests.blood`; Kraken RLE in `storage/storage_tests.blood`.

### Goose test execution

The Goose comparison binary builds and runs (`tools/goose-toolchain/goose`,
`.cache/goose/pypoe`), and `docs/blood-goose-parity.md` records fixture output
parity. The full 148-suite Goose matrix was run with `tools/goose-test` and
reported in `docs/blood-goose-matrix.md`:

- **133 Goose suites passed**, **7 failed**, **8 failed to compile/link** in the
  Goose test harness, with `--native --permissive --allow-skipped`.
- The 7 failures: `release/catalog` and `release/special_binary` need
  `lua5.1`; `articles` and `gem_format` hit a Goose test-framework
  `invalid it name` restriction; `local_client` and `validation` are runtime
  expectation mismatches; `replay` fails 28/310 environment/cache-dependent
  rows.
- The 8 compile/link failures are Goose test-wrapper/generated-C errors, not
  Blood results (`arguments`, `textures`, `storage`, `packed`, `removals`,
  `translations`, `workflows`, `profiling/semantic`).
- Without `--permissive --allow-skipped`, 35 suites fail only on optional
  skipped rows or no-assertion rows. **This matrix measures Goose runtime
  behavior in this VM, not Blood-vs-Goose output equality.**

## 4. Output parity evidence

`python3 tools/blood/compare-goose.py --write docs/blood-goose-parity.md`
compares Python, Blood and Goose binaries on `tests/fixtures/minimal_data`,
`ItemClasses`, `--game 1`:

| Case | Bytes | SHA-256 | Python=Blood=Goose |
|---|---:|---|---|
| default | 95,008 | `d377eefb4088d8a62be4ea9d0fd3331a9fb5fca54e44597ce39f7080c0c047d3` | yes |
| compact | 25,795 | `b5474bcbc7889ff48b6e3e3232a1eed91618977d7bc6f45217bbcd416f78d4ec` | yes |
| virtual | 95,038 | `fe4ba8b583838ae0d33e2036d23c10dea2cfe11dd22292df16a9f796e96c91e3` | yes |
| ascii | 95,008 | `d377eefb4088d8a62be4ea9d0fd3331a9fb5fca54e44597ce39f7080c0c047d3` | yes |
| objects+lengths | 148,886 | `ed0d6e666a94fc69ff8b4aaf7a1bc5b0ca3856c1b875bb6bc00f9bb5e7efb5fe` | yes |
| objects+compact | 76,357 | `d15eb300fe6e233f1ec69fc4b714b4543f8b084ea8d4d2556adaea168fc3776f` | yes |
| objects+lengths+compact | 76,377 | `19ead7244d93d68c03cccbd26b5803d3396f1be373074d1cb9a108dabe01133c` | yes |
| objects+ascii | 148,856 | `eb1befb0b3b6eb183921482c72a3742fad5f3558a053c0cc2e2ad673c9c8d280` | yes |
| all flags | 76,397 | `378cc65bb9c2d6215d563bc81cad3d46fff49d8c9d4345b21337f3ac92d13dfe` | yes |

`table find` also matches: finding `ItemClasses` prints `ItemClasses.dat` from
all three binaries (exit 0), and a missing table prints nothing with exit 0
from all three. `docs/blood-goose-parity.md` records `Result: PASS.`

`python3 tools/blood/parity.py` covers more cases and reports **RESULT PASS**:

- All nine `table export` option combinations and `table find` cases match
  Python, Blood and Goose on stdout, stderr and exit code.
- Missing `--data-dir` cases are compared directly between Blood and Goose;
  both emit the same message with `(root: ...)`. Python's oracle message omits
  the suffix; the script records this as a documented Python wording
  difference rather than a Blood failure.
- `--data-dir tests/fixtures/minimal_data` without table names now returns the
  same usage error as Goose/Python.
- `--version`, invalid command and missing-data errors match.

Parquet output for `ItemClasses` was compared directly with Goose: both produce
10,443 bytes with SHA-256
`bdfe0d52dba91e5737f234bbd3d1473eeaa34e67e564f37d17bd3c2b9b84b20f`.

`docs/blood-cli-parity.md` records another comparison slice: all 73
`goose/tests/fixtures/rejections.tsv` cases return the Goose exit code and
expected hint; `unique export --all --format lua|wikitext --output-dir`
produces 514 files byte-identical to Goose; `config`, `unique find/export`,
completion, `tui` and `build verify` match Goose on tested cases, including
from a temporary working directory.

**Not verified by differential runs:** successful output of the bulk export
drivers (item/mod/passive/mastery/area/monster/skill/incursion/map/module/batch)
and gem routes against Goose on real game data. Those routes have Blood
success/contract tests on synthetic fixtures, not byte-for-byte Goose
comparison. Texture PNG bytes against an external tool and all other tables
are also not differentially verified; the Goose matrix above is Goose's own
results, not a Blood-vs-Goose pass/fail matrix.

## 5. Size, cost and timing

Rough tokens are bytes / 4 (a coarse estimate, same method for each side).
"Code lines" excludes blank lines and lines whose first non-space character is
`#`. Goose production includes helper `.goose` files under test directories
and excludes `*.test.goose`; Blood production excludes `*_tests.blood` and
`data/`.

| Code | Files | Physical lines | Code lines | Rough tokens |
|---|---:|---:|---:|---:|
| Blood production | 242 | 46,565 | 43,225 | 473,155 |
| Blood tests | 182 | 13,555 | 12,518 | 158,194 |
| Blood total | 424 | 60,120 | 55,743 | 631,349 |
| Goose production | 303 | 50,907 | 49,074 | 686,165 |
| Goose tests | 148 | 14,245 | 13,686 | 200,192 |
| Python oracle production | 276 | 82,732 | 72,776 | 768,805 |
| Python oracle tests | 175 | 55,726 | 48,132 | 516,783 |

Blood production is about 91% of the Goose production line count by this
method. That is a line ratio, not a behavior-complete percentage: many ported
functions are simplified and some Goose paths are absent.

### Timings on this shared VM

| Operation | Time |
|---|---:|
| Blood warm `check` | 0.015 s |
| Blood `test` (debug, full 574) | 10.725 s |
| Blood `build --release` | 1.014 s |
| Blood `lint` | 1.298 s |
| Blood release binary size | 3,156,520 bytes |
| Goose CLI fixture export/find | completed and byte-identical (compare script) |

## 6. Design departures from Goose and why

The port keeps Goose's observable behavior and public names where Blood
allows, but it is written in idiomatic Blood rather than transliterated.

- **Effects and services instead of ambient host calls.** Functions declare
  `needs { std.sys.Fs, std.sys.Stdio, std.sys.Env }` and `fails { ... }`.
  Host access is provided at the root; tests provide `std.sys.MemFs` or
  `std.sys.Host`. File, environment and stdio access are typed effects; time
  and randomness are not yet needed by the ported code. `source` adds a typed
  `ContextStack` service for the active data-context stack.
- **FFI as typed services.** `StorageCodec`, `TextureCodec`, `SelectionRegex`,
  `TableIo` and `ParquetCodec` are `extern service`s declared in
  `package.blood`'s `Ffi` block and backed by C/C++ sources and an Arrow
  plugin. This replaces Goose's build-file C adapters and `dlopen` lookups. The
  final image, block, regex, staging and Parquet paths are real
  implementations, not caller-filled callbacks.
- **Refinement types at boundaries.** Blood's `where` refinements are used in
  production:
  - `source/source.blood`: `PatchVersion = str where patch_text_ok(self)` and
    `Sha256Hex = str where sha_text_ok(self)`, with total predicates and safe
    constructors (`patch_version`, `sha256_digest`) used by refined boundary
    APIs (`pinned_index_typed`, `resolve_pinned_typed`,
    `file_sha256_digest`, `bytes_sha256_digest`).
  - `root/settings.blood`: `SettingKey = str where setting_key_rule(self)`,
    with `setting_key`, `known_setting_key`, `setting_typed` and
    `write_setting_typed`.
  Tests in `root/refinement_tests.blood` check refined constructors against
  byte validators, typed pinning, typed settings round trips, and property
  tests with shrinking over refined inputs.
- **Model checking for a stateful subsystem.** `root/model_tests.blood`
  implements `verify.Model<ProfileParseState, ProfileLine>` for profile
  parsing. It explores every sequence of up to four lines (341 states) and
  checks that profile errors/paths and language precedence match the real
  `profile_values` parser. A deliberately wrong model is also checked to prove
  the model checker catches a two-step counterexample. This is bounded model
  checking of the parse/settings state machine, not a proof of all subsystems.
- **Owned values instead of arenas, out-params and borrowed views.** Blood
  strings and `Vec`s own their storage; helpers return values instead of
  writing through out-parameters. Where Goose identifies rows by slice
  pointers, the Blood reader uses content hashes. Where lifetime rules would
  let a view escape, the port stores an owned copy.
- **Full namespace paths instead of imports.** Blood has no imports in this
  version, so cross-module calls use `pypoe_blood.<area>.<name>`. Overloads and
  default arguments are expanded into explicit parameter lists or small helper
  names (`lookup_text`/`lookup_int`, etc.).
- **Typed errors and sum types.** Ported boundaries return typed error enums
  (`TableError`, `RootError`, `SourceError`, `MonsterError`, etc.), `Option`,
  `Result`, and unions such as status/cursor/schema enums. Exhaustive `match`,
  `Option`, `?` and `catch` replace abort codes.
- **Generics and collections.** `Vec<T>`, `Map<K, V>`, generic helpers and
  slice/pattern matching are used throughout.
- **Property tests with shrinking.** Thirteen `verify.property` tests use the
  `verify` package to draw and shrink inputs for pure algorithms.
- **Runtime data reads instead of `embed_file`.** Blood has no compile-time
  `embed_file`; data is read from `blood/data/` at runtime via the Fs service.
  The CLI also resolves bundled data relative to the executable path when
  possible, so it works outside the repo root. This adds runtime I/O and path
  lookup.
- **CLI shape.** The Blood entry point calls `pypoe_blood.root.run` and maps
  `i64` exit codes to `u8`. The command index is the single source of truth for
  command names, options, aliases, help and completion. All command phrases
  dispatch to real drivers or exact native-build errors; unsupported network
  actions return errors rather than fake output.
- **Known design debt.** `root/routes.blood` still mixes parsing, validation,
  unique/site/tui families and dispatch in one module, and `root/cli_*.blood`
  files duplicate option/table/publish helper code. Extracting a shared CLI
  layer and splitting route families is the next structural cleanup.

## 7. Tools, scripts and docs

- **Goose comparison toolchain**: `tools/goose-toolchain/setup-toolchain.sh`
  downloads prebuilt Goose v2026.6, unpacks Ubuntu 24.04 development packages
  (ICU, libevent, libcurl, OpenSSL, PCRE2, Brotli) into a private sysroot,
  downloads and verifies pyooz 0.0.8 Kraken sources, repairs `-dev` symlinks to
  system runtimes, writes `tools/goose-toolchain/goose` and
  `tools/goose-toolchain/cc`, and supports `goose install-ooz`.
- **Blood tooling**: `tools/blood/setup-toolchain.sh` (Blood, Clang/lld,
  ImageMagick runtime, pyooz, Arrow/Parquet 16.1.0, builds
  `libpypoe_codec.a`, `libpypoe_tables.a` and `pypoe_parquet.so`, writes
  relocatable wrappers), `tools/blood/blood`, `tools/blood/clang`,
  `tools/blood/parity.py`, `tools/blood/compare-goose.py` (Python/Blood/Goose
  fixture matrix), `tools/blood/mapping.py` (suite mapping table and `--check`),
  `tools/blood/check.sh` (check/test/lint/release build driver),
  `tools/blood/README.md`.
- **Docs**: `docs/blood-port-report.md` (this report),
  `docs/blood-test-mapping.md` (generated 148-row mapping),
  `docs/blood-goose-parity.md` (generated table parity evidence),
  `docs/blood-goose-matrix.md` (Goose self-matrix),
  `docs/blood-cli-parity.md` (CLI parity evidence and known differences).
  Goose's 27 docs and 182 tools are inherited from `refactor/goose`; they were
  not rewritten in Blood. Only the Blood-specific tools and docs above are new.
  Whether the shared Goose tools/scripts/docs must be rewritten in Blood is
  still an open scope question (section 9).

## 8. Reproduce

```sh
# Rootless toolchains (run once, or after clearing .cache)
bash tools/goose-toolchain/setup-toolchain.sh
bash tools/blood/setup-toolchain.sh

# Build and verify Blood
cd blood
../tools/blood/blood check
../tools/blood/blood test
../tools/blood/blood lint
../tools/blood/blood build --release -o ../.cache/pypoe-blood
cd ..

# Output parity against Python and Goose
python3 tools/blood/compare-goose.py --write docs/blood-goose-parity.md
python3 tools/blood/parity.py

# Regenerate the Goose-to-Blood test mapping
python3 tools/blood/mapping.py > docs/blood-test-mapping.md
python3 tools/blood/mapping.py --check
```

## 9. Open items and what is needed from Fábio

1. **Bulk exporter completeness.** Finish full Goose parity for item export
   (CSD outcome/soulcore/charm text, PNG artwork composition, map/batch
   projections), mod/passive/mastery/skill CSD quantifier lookup tables,
   mastery/passive artwork/images-dir, every PoE2 skill schema variant, remaining
   map/module topics and artwork, and the missing batch families (`items`,
   `uniques`, `mods`, `passive`, `area`, etc.). Add differential runs on real
   game data for those routes.
2. **Gem projection/package depth.** Finish full CSD description/section
   rendering in gem projection, package artwork copying, and move `gem find`
   onto the gem table loader. Decide whether the ICU folding adapter is needed.
3. **Goose suite failures.** `release/catalog` and `release/special_binary`
   need `lua5.1` installed in this VM. The `articles`/`gem_format` invalid test
   name errors, the storage/packed/translations/replay harness issues, and
   `local_client`/`validation` expectations need either a newer/pinned
   `goose-test` framework or permission to patch the Goose test harness (the
   Goose source is currently left untouched).
4. **Blood-vs-Goose differential matrix.** The current Goose matrix measures
   Goose itself. Full parity evidence for bulk/gem routes needs a differential
   runner with real game data; confirm whether to prioritize fixtures that
   exercise those routes.
5. **Optional capabilities.** Full `build download`, live wiki login/publish/
   verify/compare/audit, and upstream schema download need network access and
   API credentials/approval; `site export --live` and `wiki` routes currently
   match Goose native behavior by returning unavailable. Say whether network
   parity is in scope for this environment.
6. **Design and artifact cleanup.** Split `root/routes.blood` and share the
   duplicated CLI option/table/publish helpers across `root/cli_*.blood`.
   Decide whether prebuilt `blood/ffi/lib/*` and `blood/pypoe_blood` should
   stay tracked or be built only by setup scripts.
7. **Tools and docs scope.** Confirm whether Goose's shared tools, the repo
   scripts and 27 Goose docs must be rewritten in Blood, or whether shared
   Goose tooling plus Blood-specific wrappers and docs (current state) is
   enough.
8. **Test depth.** Strengthen the remaining 28 mapped Blood test files that
   currently have only one test block.
