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

Verification block for this report (run on 2026-12-31 from the shared VM):

| Command | Result |
|---|---|
| `cd blood && ../tools/blood/blood check` | `ok: check`; 0.012 s warm |
| `cd blood && ../tools/blood/blood test` | **515 picked, 515 passed, 0 failed, 0 skipped, 0 refused**; 8.927 s |
| `cd blood && ../tools/blood/blood test --release` | **515 picked, 515 passed, 0 failed, 0 refused**; 64.037 s |
| `cd blood && ../tools/blood/blood build --release` | ok; 0.657 s; `blood/pypoe_blood` is 2,472,488 bytes |
| `cd blood && ../tools/blood/blood lint` | exits **0**; **0 warnings**; 2,405 advice findings remain (not warnings) |
| `python3 tools/blood/mapping.py --check` | **148 total, 148 mapped, 0 missing** |
| `python3 tools/blood/compare-goose.py` | **Result: PASS** (9 valid export cases + 2 find cases) |
| `python3 tools/blood/parity.py` | **RESULT PASS** (missing-data-dir cases compare Blood with Goose directly; the Python wording difference is documented) |
| Goose matrix (`docs/blood-goose-matrix.md`) | **133 passed, 7 failed, 8 compile/link failed** out of 148 suites, with `--native --permissive --allow-skipped` |

CLI probes on the release binary:

| Command | Observed |
|---|---|
| `blood --help` | exit 0, exact Goose/Python help text (1,945 bytes) |
| `blood table find ItemClasses.dat --game 1` | exit 0, `ItemClasses.dat` |
| `blood wiki compare --live` | exit 1, `Error: pypoe wiki compare is unavailable in this native build.` (same as Goose native) |
| `blood build download --patch 1.0.0` | exit 1, network-download unavailable message matching Goose native behavior |

## Verdict first

**Every Goose area now has a Blood port, the Blood package is green and the
CLI routes every command in the checked-in command index. Full behavioral
parity with `refactor/goose` is still not reached.** The Blood tree has **242
production `.blood` files (43,042 physical lines)** and **180 test files
(12,016 physical lines, 515 `test` blocks)** across all areas: `formats`,
`game`, `storage`, `tables`, the root modules and CLI, `maintainer`,
`profiling`, `gems`, `release`, `knowledge`, `bench`, `passives`, `modifiers`,
`areas`, `source`, `patch_report`, `maps`, `monsters`, `incursion`, `browser`,
`selection` and `support`.

Verified strengths:

- All 148 Goose `*.test.goose` suites are mapped to at least one Blood test
  file, and all 515 Blood tests pass in debug and release runs.
- Output parity on the fixture table slice is byte-identical across Python,
  Blood and the real Goose CLI for nine `table export` option combinations and
  two `table find` cases (`docs/blood-goose-parity.md`). `tools/blood/parity.py`
  passes all cases.
- Table export supports loose files, GGPK archives, bundle indexes with stored
  Ooz chunks, Parquet via Arrow/ZSTD, and shadow staging. The Blood Parquet file
  for `ItemClasses` is byte-identical to Goose (`10,443` bytes, SHA-256
  `bdfe0d52dba91e5737f234bbd3d1473eeaa34e67e564f37d17bd3c2b9b84b20f`).
- C FFI is real: pyooz Kraken + Brotli (`pypoe_decode_block`), MagickWand/bcdec
  texture decode and PNG encode, PCRE2 regex, POSIX staging and a dlopen Arrow
  Parquet plugin. No caller-filled codec callback remains in the final paths.
- The CLI dispatcher wires every command in `blood/data/commands.tsv` into a
  route driver or an exact native-build error; there is no generic
  "not wired" placeholder left in the dispatcher. Route option parsing,
  aliases, completion, help, config, unique export, site export, table
  find/export, schema generation and 73 rejection cases match Goose/Python
  (`docs/blood-cli-parity.md`).
- Refinement types and model checking are now used in real production and test
  code (section 6): `PatchVersion`, `Sha256Hex`, `SettingKey`, and a
  `verify.Model` profile-parser state-space check.
- `blood lint` exits 0 with zero warnings; 2,405 advice-level findings remain.

Known gaps:

- **CLI drivers are not all behavior-complete.** The gem pipeline still has
  stubbed/empty table data, and `gem inspect`, `gem export`, `gem package` only
  validate and then return typed errors. Bulk exporters (`item`, `mod`,
  `passive`, `mastery`, `area`, `monster`, `skill`, `incursion`, `map`,
  `module`, `batch`) execute real draft generation from loose/extracted DAT
  data through bundle-aware loaders, but several Goose paths are partial: no
  artwork/image publishing in most drivers, skill CSD text translation and
  quality are incomplete, map atlas and most module topics are missing, and
  batch only covers a subset of families.
- **Goose suite matrix:** 133 of 148 Goose suites pass under the Goose test
  framework; 7 fail (missing `lua5.1`, Goose test-framework invalid test names,
  and environment/expectation differences) and 8 fail to compile/link in the
  Goose harness itself (`docs/blood-goose-matrix.md`). Blood tests are not a
  line-for-line copy of every Goose assertion.
- A Kraken-compressed Ooz fixture test is still absent; storage tests use a
  stored Ooz chunk around a real bundle index while the FFI path calls pyooz
  `Kraken_Decompress`.
- Parquet build portability: the plugin path is absolute into
  `.cache/blood-ffi/arrow`; re-run `tools/blood/setup-toolchain.sh` if the
  workspace moves.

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
tests, all other `.blood` files are production code. There are **242 production
files / 43,042 lines**, **180 test files / 12,016 lines**, and **515 test
blocks**.

| Blood area | Production files | Production lines | Test files | Test lines | Test blocks | State |
|---|---:|---:|---:|---:|---:|---|
| `areas` | 1 | 844 | 1 | 87 | 2 | ported; CLI driver delegates to area exporters; art publishing partial |
| `bench` | 17 | 1,860 | 1 | 286 | 15 | ported; CLI orchestration partial |
| `browser` | 1 | 87 | 1 | 24 | 2 | ported; live catalogue assembly missing |
| `formats` | 9 | 1,767 | 9 | 991 | 40 | ported; real texture FFI (MagickWand + bcdec) |
| `game` | 12 | 3,021 | 6 | 1,300 | 42 | ported |
| `gems` | 18 | 2,004 | 1 | 191 | 17 | helpers/audit ported; table loader/catalogue pipeline incomplete |
| `incursion` | 2 | 148 | 2 | 78 | 4 | ported; CLI room projection; artwork extraction missing |
| `knowledge` | 11 | 2,035 | 4 | 287 | 11 | ported; profile/derive/reason simplified |
| `maintainer` | 44 | 7,531 | 30 | 1,493 | 56 | ported; all 29 suites mapped; many entry points simplified |
| `maps` | 3 | 180 | 3 | 94 | 4 | ported; CLI series export; atlas/artwork partial |
| `modifiers` | 3 | 420 | 3 | 182 | 7 | ported; CLI driver ports fields/slots/weights; CSD stat text simplified |
| `monsters` | 1 | 318 | 3 | 136 | 5 | ported; CLI page export uses ported body; artwork partial |
| `package.blood` | 1 | 23 | 0 | 0 | 0 | package and FFI wiring |
| `passives` | 5 | 644 | 5 | 299 | 7 | ported; CLI drivers port PoE1/PoE2 pages and masteries; art partial |
| `patch_report` | 1 | 530 | 1 | 66 | 5 | ported |
| `profiling` | 30 | 2,409 | 20 | 371 | 20 | ported; parts simplified |
| `release` | 4 | 2,067 | 3 | 317 | 10 | ported; materialized mat table path reports neutral error |
| `root` + `main` + `cli` | 68 | 14,314 | 81 | 4,703 | 235 | modules and full CLI dispatcher wired; several drivers partial (below) |
| `selection` | 1 | 58 | 1 | 116 | 4 | ported; real PCRE2 FFI |
| `source` | 1 | 743 | 1 | 199 | 6 | ported; refined boundary types |
| `storage` | 5 | 900 | 1 | 239 | 7 | ported; Ooz/Kraken + Brotli FFI and bundle index |
| `support` | 1 | 32 | 1 | 27 | 1 | ported |
| `tables` | 3 | 1,107 | 2 | 530 | 15 | ported; JSON/GGPK/bundle + Arrow Parquet + shadow staging + catalog |

### Wired and verified

- `formats`: UTF-16 helpers, paths, IDL, mat, passive graph, stat filters,
  JSON-like keyvalues, object stats, DDS header validation, texture decode and
  PNG32 encode.
- `game`: DAT layouts, cells, strings, languages, requirements, reader, index,
  stats, descriptions, links, mods, equipment numbers, passive rows.
- `storage`: safe/key handling, headers, GGPK lookup, loose fallback, Brotli,
  Ooz/Kraken/LZNA/BitKnit decode, bundle open/read, `_.index.bin` index loading,
  directory scan, `index_data`, `load`, `extract`. Unit tests cover GGPK
  records, a synthetic bundle index with a stored Ooz chunk, and Ooz block size
  rejection.
- `tables`: JSON table writer, JSON options, non-finite float handling, loose
  export, GGPK export, bundle export, `table find`, option/language/shadow
  validation, and Parquet export through the Arrow ZSTD writer with 16,384-row
  groups. Parquet output matches Goose bytes for `ItemClasses`.
- C FFI: `blood/ffi/pypoe_codec.cpp` plus vendored pyooz sources built into
  `libpypoe_codec.a`; `blood/ffi/texture_codec.c` loads MagickWand 7 or 6 for
  PNG/extra formats and uses Pillow-compatible BC1/BC2/BC3 plus bcdec BC7
  decoding; `blood/selection/regex.c` for PCRE2; `blood/ffi/table_io.cpp`
  provides POSIX staging and an Arrow dlopen plugin. `StorageCodec`,
  `TextureCodec`, `SelectionRegex`, `TableIo` and `ParquetCodec` are typed
  `extern service`s.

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
| `item find`, `gem find` | Discovery over loose/extracted DAT files only; no bundle-backed discovery |
| `item export`, `ascendancy export` | Ascendancy close port; item export implements core fields, requirements, defences/weapon/flask, tags, visuals, flavour, implicits and publishing, but not full `.it` inheritance, PoE1 extensions, exact title rules, map/batch handling or images |
| `mod export`, `passive export`, `mastery export` | Real draft generation for mods/passives/masteries (wikitext/Lua, selection filters, review files, collision checks); stat text uses deterministic id/min/max lines rather than CSD templates; images/artwork and some list fixtures missing |
| `area export`, `monster export`, `incursion export` | Real area/monster/incursion page export using ported helpers; incursion artwork extraction missing; area relies on helper-level exporters |
| `skill export` | Selection and header/mechanics/level stat pairs via existing skill helpers; CSD stat-description translation, quality and full PoE2 schema handling incomplete |
| `map export`, `module export` | Map series/item export pages; module minimap/tags/gemtags/keywords; atlas, most other module topics and artwork missing |
| `batch export` | Batch frame/manifest and PoE1 map-series/lua-minimap families; other families return typed failures |
| `gem check`, `gem inspect`, `gem export`, `gem package` | Selector/usage/baseline/output validation and delegation to existing helpers; the gem pipeline tables are empty/stubbed, so real gem output and `gem package` are not complete |

### Ported but simplified or partial

These parts exist as typed Blood code with tests, but do not cover every Goose
behavior. Treat this list as the parity backlog.

- **Gems**: `GEM_TABLES` is empty and `gem_table` returns an empty table; full
  catalogue/projection/package/storage staging and the ICU folding adapter are
  not wired. Helpers and audit checks exist and are tested. This is the largest
  behavioral gap.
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
- **Codec fixture depth**: the Ooz storage test uses a stored (uncompressed)
  chunk around a real bundle index; the FFI path itself calls real
  `Kraken_Decompress`, but no Kraken-compressed fixture test exists in the
  Blood suite. Texture tests decode compressed fixture DDS files and write PNG32.
- **Parquet build portability**: `libpypoe_tables.a` embeds the absolute plugin
  path in `.cache/blood-ffi/arrow` via `PYPOE_PARQUET_PLUGIN`, and
  `pypoe_parquet.so` has an absolute RUNPATH into `.cache/blood-ffi/arrow`.
  Re-run `tools/blood/setup-toolchain.sh` if the workspace moves.

### Production C/FFI files

| Goose C adapter | Blood counterpart |
|---|---|
| `source/cache.c`, `source/cwd.c`, `source/digest.c` | `source.blood` uses `std.sys.Fs`/`std.crypto`/`std.sys.Env` |
| `storage/storage.goose` Ooz source list + `codec.cpp` | `blood/ffi/pypoe_codec.cpp` + `libpypoe_codec.a` |
| `formats/wand.c` | `blood/ffi/texture_codec.c` + `formats/texture.blood` (`TextureCodec`) |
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
- `../tools/blood/blood test` passes: **515 picked, 515 passed, 0 failed,
  0 skipped, 0 refused** (8.927 s).
- `../tools/blood/blood test --release` passes the same 515 tests in 64.037 s.
- `../tools/blood/blood build --release` succeeds in 0.657 s;
  `blood/pypoe_blood` is 2,472,488 bytes.
- `../tools/blood/blood lint` exits **0** with **0 warnings** and 2,405
  advice-level findings (mostly `needless_clone`, `manual_for_else` and
  `unmarked_copy`).
- `python3 tools/blood/mapping.py --check` reports **148 total, 148 mapped,
  0 missing**.

Mapping summary:

- Goose `*.test.goose` suites: **148**.
- Suites with at least one mapped Blood test file: **148** (0 missing).
- Blood test files: 180; `test "..."` blocks: 515.
- Mapping by area (Blood files / tests): `goose/tests` 65 suites -> root
  tests; `maintainer` 29 suites -> 30 maintainer files / 56 tests; `profiling`
  20 suites -> 20 files / 20 tests; `passives` 5 files / 7 tests; `formats` 9
  files / 40 tests; `game` 6 files / 42 tests; `release` 3 files / 10 tests;
  `knowledge` 4 files / 11 tests; plus all smaller areas (see the generated
  table for each suite and count).

Each mapped suite has at least one real contract test; the mapping does not
claim that every Goose assertion is mirrored.

### Test shape

- Tests use `test "..." { ... }` and real assertions against fixture data or
  synthesized DAT tables. New route-level tests in
  `root/route_driver_tests.blood` drive real handlers through `run_routes`.
- Fake layers are used where they fit: `std.sys.MemFs` in file-system tests and
  `std.sys.Host` for host authority; several tests provide `StorageCodec`,
  `TextureCodec`, `TableIo` or `ParquetCodec` directly to exercise real FFI.
- Thirteen property tests use `verify.property(seed:, trials:)` from
  `pkg/verify` (with shrinking and tape replay).
- Model checking is used in `root/model_tests.blood`: a `verify.Model` for
  profile parsing explores all 341 states reachable from sequences of up to
  four profile lines and checks error/path/language-precedence invariants; a
  second deliberately wrong model test is caught with a two-step witness.
- Refinement types are covered in `root/refinement_tests.blood`.

### Goose test execution

The Goose comparison binary builds and runs (`tools/goose-toolchain/goose`,
`.cache/goose/pypoe`), and `docs/blood-goose-parity.md` records fixture output
parity. The full 148-suite Goose matrix was run with `tools/goose-test` and
reported in `docs/blood-goose-matrix.md`:

- **133 suites passed**, **7 failed**, **8 failed to compile/link** in the Goose
  test harness, with `--native --permissive --allow-skipped`.
- The 7 failures: `release/catalog` and `release/special_binary` need
  `lua5.1`; `articles` and `gem_format` hit a Goose test-framework
  `invalid it name` restriction; `local_client` and `validation` are runtime
  expectation mismatches; `replay` fails 28/310 environment/cache-dependent
  rows.
- The 8 compile/link failures are Goose test-wrapper/generated-C errors, not
  Blood results (`arguments`, `textures`, `storage`, `packed`, `removals`,
  `translations`, `workflows`, `profiling/semantic`).
- Without `--permissive --allow-skipped`, 35 suites fail only on optional
  skipped rows or no-assertion rows. This matrix measures Goose runtime
  behavior in this VM, not absence of Blood tests.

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
and gem routes against Goose on real game data; all other tables; texture PNG
bytes against an external tool; and the 148 Goose tests were not run as a
Blood-vs-Goose pass/fail matrix (the Goose matrix is Goose's own results).

## 5. Size, cost and timing

Rough tokens are bytes / 4 (a coarse estimate, same method for each side).
"Code lines" excludes blank lines and lines whose first non-space character is
`#`. Goose production includes helper `.goose` files under test directories
and excludes `*.test.goose`; Blood production excludes `*_tests.blood` and
`data/`.

| Code | Files | Physical lines | Code lines | Rough tokens |
|---|---:|---:|---:|---:|
| Blood production | 242 | 43,042 | 40,058 | 432,100 |
| Blood tests | 180 | 12,016 | 11,236 | 141,800 |
| Blood total | 422 | 55,058 | 51,294 | 573,900 |
| Goose production | 303 | 50,907 | 49,074 | 686,165 |
| Goose tests | 148 | 14,245 | 13,686 | 200,192 |
| Python oracle production | 276 | 82,732 | 72,776 | 768,805 |
| Python oracle tests | 175 | 55,726 | 48,132 | 516,783 |

Blood production is about 85% of the Goose production line count by this
method. That is a line ratio, not a behavior-complete percentage: many ported
functions are simplified and some Goose paths are absent.

### Timings on this shared VM

| Operation | Time |
|---|---:|
| Blood warm `check` | 0.012 s |
| Blood `test` (debug, full 515) | 8.927 s |
| Blood `test --release` (full 515) | 64.037 s |
| Blood `build --release` | 0.657 s |
| Blood release binary size | 2,472,488 bytes |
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
  `Result`, and unions such as status/cursor/schema enums; 61 public enums are
  defined. Exhaustive `match`, `Option`, `?` and `catch` replace abort codes.
- **Generics and collections.** `Vec<T>`, `Map<K, V>`, generic helpers and
  slice/pattern matching are used throughout; 2,128 `Vec<...>` occurrences and
  157 `Map<...>` occurrences appear in the tree.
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
  wrappers), `tools/blood/blood`, `tools/blood/clang`,
  `tools/blood/parity.py`, `tools/blood/compare-goose.py` (Python/Blood/Goose
  fixture matrix), `tools/blood/mapping.py` (suite mapping table and `--check`),
  `tools/blood/check.sh` (check/test/lint/release build driver),
  `tools/blood/README.md`.
- **Docs**: `docs/blood-port-report.md` (this report),
  `docs/blood-test-mapping.md` (generated 148-row mapping),
  `docs/blood-goose-parity.md` (generated table parity evidence),
  `docs/blood-goose-matrix.md` (full Goose suite matrix),
  `docs/blood-cli-parity.md` (CLI parity evidence and known differences).
  Goose's 27 docs and 182 tools are inherited from `refactor/goose`; they were
  not rewritten in Blood. Only the Blood-specific tools and docs above are new.

## 8. Reproduce

```sh
# Rootless toolchains (run once, or after clearing .cache)
bash tools/goose-toolchain/setup-toolchain.sh
bash tools/blood/setup-toolchain.sh

# Build and verify Blood
cd blood
../tools/blood/blood check
../tools/blood/blood test
../tools/blood/blood test --release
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

1. **Gem pipeline is the top behavior gap.** `GEM_TABLES` is empty and the
   full catalogue/projection/package/storage staging is not wired, so
   `gem inspect/export/package` cannot complete real work. Decide whether to
   prioritize completing the gem pipeline next.
2. **Bulk exporter completeness.** Finish full Goose parity for item exports
   (`.it` inheritance, PoE1 extensions, title rules), CSD stat-text rendering
   (mods/masteries/skills), skill quality/descriptions, map atlas, remaining
   module topics, all batch families, and artwork/image publishing across
   drivers. Add differential runs on real game data for those routes.
3. **Goose suite failures.** `release/catalog` and `release/special_binary`
   need `lua5.1` installed in this VM. The `articles`/`gem_format` invalid test
   name errors, the storage/packed/translations/replay harness issues, and
   `local_client`/`validation` expectations need either a newer/pinned
   `goose-test` framework or permission to patch the Goose test harness (the
   Goose source is currently left untouched).
4. **Optional capabilities.** Full `build download`, live wiki login/publish/
   verify/compare/audit, and upstream schema download need network access and
   API credentials/approval; `site export --live` and `wiki` routes currently
   match Goose native behavior by returning unavailable. Say whether network
   parity is in scope for this environment.
5. **Portability and fixtures.** Add a Kraken-compressed Ooz fixture test and
   make the Parquet plugin path relocatable (or keep documenting that
   `tools/blood/setup-toolchain.sh` must run after moving the workspace).
6. **Tools and docs scope.** Confirm whether Goose's shared tools, the repo
   scripts and 27 Goose docs must be rewritten in Blood, or whether shared
   Goose tooling plus Blood-specific wrappers and docs (current state) is
   enough.
