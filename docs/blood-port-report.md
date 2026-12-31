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
| `cd blood && ../tools/blood/blood check` | `ok: check` |
| `cd blood && ../tools/blood/blood test` | **474 picked, 474 passed, 0 failed, 0 skipped, 0 refused** |
| `cd blood && ../tools/blood/blood test --release` | **474 picked, 474 passed, 0 failed, 0 refused**; 42.2 s |
| `cd blood && ../tools/blood/blood build --release` | ok; `blood/pypoe_blood` is 850,472 bytes |
| `cd blood && ../tools/blood/blood lint` | exits **1** with 1,420 advice findings (mostly `needless_clone`: 1,105; also `unmarked_copy`, `silent_catch`, `manual_for_else`, unused locals/params); not clean |
| `python3 tools/blood/mapping.py --check` | **148 total, 148 mapped, 0 missing** |
| `python3 tools/blood/compare-goose.py` | **Result: PASS** (9 valid export cases + 2 find cases) |
| `python3 tools/blood/parity.py` | **FAIL (2)**; details in section 4 |
| Goose suites spot-checked with `tools/goose-test` | keyvalues 8/8, tables 4/4, readers 13/13, maintainer_wikitext 13/13 passed; storage suite failed to compile (`gt_fail_raw` / `temp_dir` framework error) |

## Verdict first

**Every Goose area has a Blood port and the Blood package is green, but full
behavioral parity with `refactor/goose` is not reached yet.** The Blood tree has
232 production `.blood` files (36,238 physical lines) and 170 test files
(10,386 lines, 474 `test` blocks) across all areas: `formats`, `game`,
`storage`, `tables`, the root modules and CLI, `maintainer`, `profiling`,
`gems`, `release`, `knowledge`, `bench`, `passives`, `modifiers`, `areas`,
`source`, `patch_report`, `maps`, `monsters`, `incursion`, `browser`,
`selection` and `support`.

Verified strengths:

- All 148 Goose `*.test.goose` suites are mapped to at least one Blood test
  file, and all 474 Blood tests pass in debug and release runs.
- Output parity on the fixture table slice is byte-identical across Python,
  Blood and the real Goose CLI for nine `table export` option combinations and
  two `table find` cases (`docs/blood-goose-parity.md`).
- Table export now supports loose files, GGPK archives, bundle indexes with
  stored Ooz chunks, Parquet via Arrow/ZSTD, and shadow staging. The Blood
  Parquet file for `ItemClasses` is byte-identical to Goose (`10,443` bytes,
  SHA-256 `bdfe0d52dba91e5737f234bbd3d1473eeaa34e67e564f37d17bd3c2b9b84b20f`).
- C FFI is real: pyooz Kraken + Brotli (`pypoe_decode_block`), MagickWand/bcdec
  texture decode and PNG encode, PCRE2 regex, POSIX staging and a dlopen Arrow
  Parquet plugin. No caller-filled codec callback remains in the final paths.

Known gaps:

- **CLI dispatch**: only `table find`, `table export`, `--help` and `--version`
  are wired. Other known command phrases are validated against the command
  index and then return `Error: command '<...>' is not wired in the Blood CLI
  yet`. No route prints fake output.
- Several subsystem implementations are helper-level or simplified (see
  section 2), and two `parity.py` cases still differ (see section 4).
- **Refinement types and model checking are not used yet.** Ten property tests
  with shrinking are used.
- A full pass/fail matrix of Goose suites has not been run; only the spot
  checks listed above were verified, and `goose/storage/tests/storage.test.goose`
  does not compile with the Goose testing framework on this machine.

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
| `docs/` | 27 Goose docs | guides, plans (`goose.md`, `goose-tests.md`), images; plus three Blood evidence docs |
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
tests, all other `.blood` files are production code. There are **232 production
files / 36,238 lines**, **170 test files / 10,386 lines**, and **474 test
blocks**.

| Blood area | Production files | Production lines | Test files | Test lines | Test blocks | State |
|---|---:|---:|---:|---:|---:|---|
| `areas` | 1 | 844 | 1 | 87 | 2 | ported |
| `bench` | 17 | 1,856 | 1 | 286 | 15 | ported; CLI orchestration partial |
| `browser` | 1 | 87 | 1 | 24 | 2 | ported; live catalogue assembly missing |
| `formats` | 9 | 1,767 | 9 | 991 | 40 | ported; real texture FFI (MagickWand + bcdec) |
| `game` | 12 | 3,021 | 6 | 1,300 | 42 | ported |
| `gems` | 18 | 2,004 | 1 | 191 | 17 | ported; table loader/catalogue partially wired |
| `incursion` | 2 | 148 | 2 | 78 | 4 | ported; batch wiki writer adapter missing |
| `knowledge` | 11 | 2,036 | 4 | 287 | 11 | ported; profile/derive/reason simplified |
| `maintainer` | 44 | 7,535 | 30 | 1,493 | 56 | ported; all 29 suites mapped; many entry points simplified |
| `maps` | 3 | 180 | 3 | 94 | 4 | ported; full export/batch adapter missing |
| `modifiers` | 3 | 420 | 3 | 182 | 7 | ported |
| `monsters` | 1 | 318 | 3 | 136 | 5 | ported |
| `passives` | 5 | 644 | 5 | 299 | 7 | ported; some export entry points adapter-only |
| `patch_report` | 1 | 530 | 1 | 66 | 5 | ported |
| `profiling` | 30 | 2,412 | 20 | 371 | 20 | ported; parts simplified |
| `release` | 4 | 2,064 | 3 | 317 | 10 | ported; materialized mat table path reports neutral error |
| `root` + root files (`main`, `cli`) | 59 | 7,620 | 71 | 3,073 | 194 | modules ported; only table/help/version CLI routes wired |
| `selection` | 1 | 58 | 1 | 116 | 4 | ported; real PCRE2 FFI |
| `source` | 1 | 655 | 1 | 199 | 6 | ported |
| `storage` | 5 | 900 | 1 | 239 | 7 | ported; Ooz/Kraken + Brotli FFI and bundle index |
| `support` | 1 | 32 | 1 | 27 | 1 | ported |
| `tables` | 3 | 1,107 | 2 | 530 | 15 | ported; JSON/GGPK/bundle + Arrow Parquet + shadow staging |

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

### Ported but simplified, partial or not wired

These parts exist as typed Blood code with tests, but do not yet cover every
Goose behavior. Treat this list as the parity backlog.

- **CLI dispatch**: `blood/root/main.blood` only dispatches `table find`,
  `table export`, help and version. All other known command phrases validate
  the argument phrase against `commands.tsv` and return
  `command '<...>' is not wired in the Blood CLI yet`. The 65-row command index
  is loaded and checked, but command implementations are not attached.
- **Gems**: `GEM_TABLES` is empty and `gem_table` returns an empty table;
  full catalogue/projection/package/storage staging and the ICU folding adapter
  are not wired. Helpers and audit checks exist and are tested.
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
- **Root modules**: item loaders, skill tables, batch I/O, discovery, wiki
  export, schema generation and gem CLI writers are partly helper-level;
  several orchestration functions are not ported.
- **Leaf areas**: map/monster/passive/modifier area export orchestration and
  batch/wiki writers are partly adapter-only; browser live catalogue assembly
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
- **Refinement types / model checking**: not used yet (see section 6).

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
`python3 tools/blood/mapping.py --write docs/blood-test-mapping.md`. Every
mapped Blood test file starts with a `// Goose suite: goose/...test.goose`
header. One Blood file can cover more than one Goose suite when the suites
share contracts.

### Verified results

Run from `blood/`:

- `../tools/blood/blood check` passes (`ok: check`).
- `../tools/blood/blood test` passes: **474 picked, 474 passed, 0 failed,
  0 skipped, 0 refused**.
- `../tools/blood/blood test --release` passes the same 474 tests in 42.2 s.
- `../tools/blood/blood build --release` succeeds; `blood/pypoe_blood` is
  850,472 bytes.
- `../tools/blood/blood lint` exits **1** with 1,420 advice findings. The
  largest groups are `needless_clone` (1,105), `unmarked_copy` (70),
  `silent_catch` (69), `manual_for_else` (32), `swappable_str_params` (28),
  `bool_param_flag` (27) and `redundant_self_copy` (26). Lint is not clean.
- `python3 tools/blood/mapping.py --check` reports **148 total, 148 mapped,
  0 missing**.

Mapping summary:

- Goose `*.test.goose` suites: **148**.
- Suites with at least one mapped Blood test file: **148** (0 missing).
- Blood test files: 170; `test "..."` blocks: 474.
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
  synthesized DAT tables.
- Fake layers are used where they fit: `std.sys.MemFs` in file-system tests and
  `std.sys.Host` for host authority; several tests provide `StorageCodec`,
  `TextureCodec`, `TableIo` or `ParquetCodec` directly to exercise real FFI.
- Ten property tests use `verify.property(seed:, trials:)` from `pkg/verify`
  (with shrinking and tape replay) in `source`, `bench`, `support`, `root`
  commands/equipment/gems/items tests.
- Model checking (`verify.spec` / `Model`) and refinement types are **not**
  used yet; invariants are checked explicitly at boundaries with typed errors.

### Goose test execution

The Goose comparison binary builds and runs (`tools/goose-toolchain/goose`,
`.cache/goose/pypoe`), and `docs/blood-goose-parity.md` records fixture output
parity. Using `tools/goose-test` with the toolchain wrapper:

- `goose/formats/tests/keyvalues.test.goose`: 8 passed, 0 failed (105 assertions).
- `goose/tables/tests/tables.test.goose`: 4 passed, 0 failed (48 assertions).
- `goose/game/tests/readers.test.goose`: 13 passed, 0 failed (369 assertions).
- `goose/maintainer/tests/maintainer_wikitext.test.goose`: 13 passed, 0 failed
  (156 assertions).
- `goose/storage/tests/storage.test.goose`: native compile failed in the
  Goose testing framework (`gt_fail_raw` instantiated from `temp_dir` /
  `nested_directory_windows`), so it did not run.

A full 148-suite Goose pass/fail matrix has **not** been run. Blood tests are
not a line-for-line copy of every Goose assertion; each mapped suite has at
least one real contract test, and coverage depth varies by area.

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

`python3 tools/blood/parity.py` covers more cases and still reports
**FAIL (2)**:

1. **Missing data directory (`table export --offline --quiet --game 1 --data-dir
   /missing ItemClasses.dat`)**: Blood and Goose match byte-for-byte (rc=1,
   table-not-found message with `(root: /missing)`), but Python prints a
   different message (`Data directory does not exist: ...`). This is a
   Python-oracle wording difference, not a Blood/Goose mismatch.
2. **Missing table names (`table export --offline --game 1 --data-dir
   tests/fixtures/minimal_data`)**: all three return rc=2 with
   `pypoe table export: Give one or more table names, or use --all`, but Blood
   also prints `DAT schema: ...` and `Reading DAT tables from ...` to stderr
   before the usage error. Python and Goose print only the usage error.

Parquet output for `ItemClasses` was compared directly with Goose: both produce
10,443 bytes with SHA-256
`bdfe0d52dba91e5737f234bbd3d1473eeaa34e67e564f37d17bd3c2b9b84b20f`.

**Not verified by differential runs:** the rest of the CLI commands, all other
tables, texture PNG bytes, and the 148 Goose test suites were not compared
output-for-output against Goose.

## 5. Size, cost and timing

Rough tokens are bytes / 4 (a coarse estimate, same method for each side).
"Code lines" excludes blank lines and lines whose first non-space character is
`#`. Goose production includes helper `.goose` files under test directories
and excludes `*.test.goose`; Blood production excludes `*_tests.blood`.

| Code | Files | Physical lines | Code lines | Rough tokens |
|---|---:|---:|---:|---:|
| Blood production | 232 | 36,238 | 33,600 | 352,900 |
| Blood tests | 170 | 10,386 | 9,718 | 120,600 |
| Blood total | 402 | 46,624 | 43,318 | 473,500 |
| Goose production | 303 | 50,907 | 49,074 | 686,165 |
| Goose tests | 148 | 14,245 | 13,686 | 200,192 |
| Python oracle production | 276 | 82,732 | 72,776 | 768,805 |
| Python oracle tests | 175 | 55,726 | 48,132 | 516,783 |

Blood production is about 71% of the Goose production line count by this
method. That is a line ratio, not a behavior-complete percentage: many ported
functions are simplified and some Goose paths are absent.

### Timings on this shared VM

| Operation | Time |
|---|---:|
| Blood warm `check` | 29 ms (3 runs: 29, 29, 80 ms) |
| Blood `test` (debug, full 474) | 7.5 s (earlier measurement; suite grew since) |
| Blood `test --release` (full 474) | 42.2 s (measured 42,160 ms) |
| Blood warm `build --release` | 0.57 s median (earlier measurement; binary now 850,472 bytes) |
| Blood release binary size | 850,472 bytes |
| Blood `table export` fixture run | 3.3 ms median (earlier slice measurement) |
| Python `table export` fixture run | 273.8 ms median (earlier slice measurement) |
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
  `Result`, and unions such as status/cursor/schema enums; 59 public enums are
  defined. Exhaustive `match`, `Option`, `?` and `catch` replace abort codes.
- **Generics and collections.** `Vec<T>`, `Map<K, V>`, generic helpers and
  slice/pattern matching are used throughout; 1,822 `Vec<...>` occurrences and
  147 `Map<...>` occurrences in the tree.
- **Property tests with shrinking.** Ten `verify.property` tests use the
  `verify` package to draw and shrink inputs for pure algorithms.
- **Runtime data reads instead of `embed_file`.** Blood has no compile-time
  `embed_file`; data is read from `blood/data/` at runtime via the Fs service.
  This keeps the binary independent of data layout changes but adds runtime I/O
  and path lookup.
- **Not yet adopted: refinement types and model checking.** No `where`
  refinement types or `verify.spec`/`Model` checks appear in the tree yet.
  Invariants at boundaries are enforced by explicit validators and typed error
  returns. Adding refinements at integer/string boundaries and a model check for
  cache/generation state is part of the remaining design work.
- **CLI shape.** The Blood entry point calls `pypoe_blood.root.run` and maps
  `i64` exit codes to `u8`. Only the table routes, help and version are
  attached; the command index is still the single source of truth for command
  names and usage, and unknown command phrases produce the same usage-style
  errors.

## 7. Tools, scripts and docs

- **Goose comparison toolchain**: `tools/goose-toolchain/setup-toolchain.sh`
  downloads prebuilt Goose v2026.6, unpacks Ubuntu 24.04 development packages
  (ICU, libevent, libcurl, OpenSSL, PCRE2, Brotli) into a private sysroot,
  downloads and verifies pyooz 0.0.8 Kraken sources, repairs `-dev` symlinks to
  system runtimes, writes `tools/goose-toolchain/goose` and
  `tools/goose-toolchain/cc`, and supports `goose install-ooz`. This removed the
  earlier "cannot build Goose here" blocker.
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
  `docs/blood-goose-parity.md` (generated parity evidence). Goose's 27 docs
  and 182 tools are inherited from `refactor/goose`; they were not rewritten in
  Blood. Only the Blood-specific tools and docs above are new.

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
python3 tools/blood/mapping.py --write docs/blood-test-mapping.md
python3 tools/blood/mapping.py --check
```

## 9. Open items and what is needed from Fábio

1. **CLI and behavior priority.** The next pass must attach the remaining
   command adapters and replace simplified subsystem paths with full Goose
   behavior. Currently only table/help/version routes run; other commands
   return a typed "not wired" error. Confirm which commands and modules matter
   most, or confirm that the current contract-level checkpoint is acceptable.
2. **Parity cleanup.** Remove the Blood preamble print before the missing-table
   usage error, and decide whether the Python-oracle missing-directory wording
   needs alignment. Run a full Goose-suite pass/fail matrix; the storage Goose
   suite currently fails to compile in the Goose testing framework on this VM.
3. **Blood shape work.** Add refinement types at integer/string boundaries and
   at least one model check (`verify.spec`/`Model`) for a stateful subsystem;
   expand property tests and shrinking to more pure algorithms. This requested
   design work is not yet done.
4. **Behavior backlog.** Finish full behavior for gems table loading/ICU,
   release mat/client catalogue, knowledge profile/reason, maintainer pipelines,
   profiling Datalog/audits, root module orchestration, leaf export/batch
   writers and bench CLI loops. Add a Kraken-compressed Ooz fixture test.
5. **Lint and portability.** Reduce or fix the 1,420 lint advice findings
   (mainly `needless_clone`), and make the Parquet plugin path relocatable or
   document that `setup-toolchain.sh` must run after moving the workspace.
6. **Tools and docs scope.** Confirm whether Goose's shared tools, the 41
   shell scripts in the repo and 27 Goose docs must be rewritten in Blood, or
   whether shared Goose tooling plus Blood-specific wrappers (current state) is
   enough.
