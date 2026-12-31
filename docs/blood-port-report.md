# Blood port report

Branch: `refactor/blood`, created from `refactor/goose` at `0b6d8ae7`.
Toolchain: Blood `0.0.28 (#de7e0ab5)`, Clang `18.1.3 (1ubuntu1)` and lld 18
unpacked under `.cache/blood-toolchain/` by `tools/blood/setup-toolchain.sh`.
Python oracle: 3.15.3 in `.venv`.

## Verdict first

**This branch is not full parity with `refactor/goose`.** It covers about 14%
of Goose production lines (6,521 / 45,399, a line ratio, not a behavior-complete
percentage). It ports the core
data-reading slice: `formats`, the DAT reader and row reader in `game`, the
storage primitives, the JSON table writer, and `pypoe table find` / `pypoe table
export` over loose data files. That slice is fully typed, tested, and
byte-identical to Python on the checked-in fixture. The rest of the Goose tree
(`maintainer`, `profiling`, `gems`, `release`, `knowledge`, `bench`, most root
commands and features) is **not ported yet**. Section 2 lists every gap.

## 1. What `refactor/goose` contains

`refactor/goose` adds the Goose rewrite beside the Python original.

| Area | Files | Notes |
|---|---:|---|
| `goose/` source | 451 `.goose` | 65,152 lines: 45,399 production, 19,753 tests/helpers |
| `goose/data/` | 19 | schema, tables, headers, commands, enums, rules, etc. (2.8 MB) |
| `goose/game/data/` + `goose/gems/*.tsv` | 5 | keywords, links, stat lookups, projectiles, summons |
| `goose/**/*.c`, `*.h` | 14 | C adapters: `fetch.c`, `files.c`, `fold.h`, `unicode.c`, `formats/wand.c`, `browser/browser.c`, `gems/gems.c`, `bench/measure.c`, `batchcheck/measure.c`, `selection/regex.c`, `source/{cache,cwd,digest}.c`, `tests/support/offline_cdn.c` |
| Goose tests | 224 files | 149 `*test.goose` files (224 with `tests/*.goose` helpers); framework `goose-test` |
| Python original + tests | 289 + 193 files | kept as oracle; 193 Python test files |
| `tools/` | 182 | Goose wrapper, `goose-test`, `goose-lint` vendor tree, CI scripts, Python tools; not ported |
| `docs/` | 27 | guides, plans (`goose.md`, `goose-tests.md`), images |
| `.agents/skills/goose/` | 18 | language skill and examples |

Goose code by area (lines include tests in that directory):

| Area | Lines | Area | Lines |
|---|---:|---|---:|
| `goose/maintainer` | 15,607 | `goose/areas` | 816 |
| `goose/tests` | 9,469 | `goose/tables` | 749 |
| `goose/` root modules (56 files) | 9,424 | `goose/modifiers` | 694 |
| `goose/profiling` | 6,457 | `goose/source` | 670 |
| `goose/gems` | 3,867 | `goose/patch_report` | 379 |
| `goose/release` | 3,408 | `goose/monsters` | 287 |
| `goose/bench` | 3,269 | `goose/maps` | 262 |
| `goose/knowledge` | 2,847 | `goose/batchcheck` | 181 |
| `goose/game` | 2,420 | `goose/browser` | 147 |
| `goose/formats` | 1,819 | `goose/selection` | 145 |
| `goose/passives` | 1,133 | `goose/incursion` | 142 |
| `goose/storage` | 935 | `goose/support` | 25 |

The native CLI (`goose/main.goose`, 607 lines) dispatches table, item, gem,
map, area, monster, passive, modifier, module, unique, build, wiki, batch,
catalog, schema, knowledge, benchmark and maintainer commands.

## 2. What the Blood branch mirrors

All Blood code is under `blood/` beside the untouched Python and Goose sources.
Data files in `blood/data/` are byte-identical copies of the 24 Goose data files.

### Production modules

| Goose module | Blood file(s) | Status |
|---|---|---|
| `formats/formats.goose` (UTF-16) | `formats/formats.blood` | ported |
| `formats/paths.goose` | `formats/paths.blood` | ported (return values instead of out-params) |
| `formats/idl.goose` | `formats/idl.blood` | ported |
| `formats/mat.goose` | `formats/mat.blood` | ported |
| `formats/passive_graph.goose` | `formats/passive_graph.blood` | ported |
| `formats/stat_filters.goose` | `formats/stat_filters.blood` | ported |
| `formats/texture.goose` | `formats/texture.blood` | header/validation logic ported; MagickWand codec is a callback, not FFI |
| `formats/keyvalues.goose` | `formats/keyvalues.blood` | ported (parents read through `std.sys.Fs`) |
| `formats/object_stats.goose` | `formats/object_stats.blood` | ported |
| `game/game.goose` | `game/game.blood` | ported (DAT layouts, cells, strings, languages, requirement) |
| `game/catalog.goose` | `game/catalog.blood` | ported (runtime data reads instead of `embed_file`) |
| `game/reader.goose` | `game/reader.blood` | ported (row identity by content hash, not slice pointer) |
| `game/index.goose` | `game/index.blood` | ported |
| `game/stats.goose`, `stat_fractions.goose`, `description.goose`, `descriptions.goose`, `links.goose`, `mods.goose`, `equipment_numbers.goose`, `passive_rows.goose` | same names in `game/` | ported |
| `storage/storage.goose` | `storage/storage.blood` | partial: `safe`, `key`, GGPK lookup, loose fallback, brotli; bundle index / Ooz `unpack` missing |
| `storage/common.goose` | `storage/common.blood` | ported |
| `storage/directories.goose` | `storage/directories.blood` | ported (`collect_directory`); page reader not ported |
| `storage/storage.goose::headers` | `storage/headers.blood` | ported with the `brotli` package |
| `tables/table_json.goose` | `tables/table_json.blood` | ported (all five JSON options + non-finite error) |
| `tables/tables.goose` | `tables/tables.blood` | partial: loose-file export, `table find`, option validation; no bundles/GGPK/parquet/shadow staging |
| `main.goose` option parser | `cli.blood`, `main.blood` | partial: `table find` and `table export` only |
| `fetch.c`, `files.c`, `fold.h`, `unicode.c` | — | not ported (Goose-only C adapters) |

### Not ported yet

`goose/main.goose` command surface beyond `table find`/`table export`;
`maintainer/` (93 files); `profiling/` (49); `gems/` (18); `release/` (10);
`bench/` (16); `knowledge/` (13); `passives/` (12); `areas/` (2);
`modifiers/` (7); `source/` (1); `patch_report/` (3); `monsters/` (5);
`maps/` (6); `batchcheck/` (1); `browser/` (2); `selection/` (3);
`incursion/` (4); `support/` (1); all 56 root `.goose` modules except the
table slice; `tables/table_window.goose`, `tables/table_parquet.goose`;
`storage/directories.goose` page reader and `storage/storage.goose` bundle
index/Ooz decode; `game/reader.goose` is ported but its callers are not.
The 182 Goose tools, 38 shell scripts and 27 docs are not rewritten in Blood;
only the toolchain/parity scripts below are Blood-specific.

### Tests: mapping and counts

Blood has **97 tests in 18 `*_tests.blood` files, all passing** in debug and
release mode; there are no Goose test files in the Blood tree (mapping below). They map to
Goose test functions and Python cases as follows:

| Blood test file | Goose / Python origin | Tests |
|---|---|---:|
| `formats/formats_tests.blood` | `formats` UTF-16 helpers; Python `test_translations`/`test_common` vectors | 5 |
| `formats/paths_tests.blood` | `table_paths.test.goose` (`table_paths`, `unlocalized_fallback`, `localized_corruption`) | 3 |
| `formats/idl_tests.blood` | `idl.test.goose` (`idl_read`, `idl_write_and_extend`, `idl_small`) | 5 |
| `formats/mat_table_tests.blood` | `mat_table.test.goose` (`mat_table_sample`, `mat_table_errors`, `mat_table_mixed_spans`) | 3 |
| `formats/passive_graph_tests.blood` | Python `test_passive_graph` cases | 5 |
| `formats/stat_filters_tests.blood` | Python `test_stat_filters` cases | 4 |
| `formats/keyvalues_tests.blood` | `keyvalues.test.goose` (`keyvalues_read/write/merge/templates/cyclic/effective/abstract`) + Python cases | 8 |
| `formats/object_stats_tests.blood` | `keyvalues.test.goose::object_stats_effective` | 3 |
| `game/game_tests.blood` | DAT reader / layout / language / requirement; `test_dat`, `test_dat_layouts`, `test_dat_properties`, fixture | 10 |
| `game/reader_tests.blood` | `readers.test.goose` (aliases, schema_ownership, rows, indexed, edits, relations, list_index, string_index) | 8 |
| `game/game_description_tests.blood` | `descriptions.tsv` fixture and tag cases | 3 |
| `game/game_links_tests.blood` | `links.tsv` fixture and keyword/wiki arguments | 4 |
| `game/game_mods_tests.blood` | mod domains, CSD, matches, intervention/counterfactual, passive rows, equipment numbers | 8 |
| `game/game_stats_tests.blood` | stat translation, bounds, fractional stats, progression, row index/links | 9 |
| `storage/storage_tests.blood` | `storage.test.goose` (`storage_formats`, directory paths, key/safe, GGPK, extraction) | 6 |
| `tables/table_json_tests.blood` | `test_json.py` + JSON option/non-finite/float/escape cases | 6 |
| `tables/tables_tests.blood` | `tables.test.goose` (`itemclasses_export`, `itemclasses_compact_export`, `table_search`, `missing_table_candidates`) | 5 |
| `cli_tests.blood` | CLI contract cases (byte parity, exit codes, errors) | 2 |
| **Total** | | **97** |

There is no Goose test framework on the Blood side; native `blood test`
covers the same cases and adds Python-oracle cases. `goose/tests/**` (108
files, 9,469 lines) and the 224 Goose test files are not ported as Blood
tests, except the cases listed above.

Selected Python oracle suites (`test_idl`, `test_table_paths`,
`test_stat_filters`, `test_passive_graph`, `test_dat`, `test_dat_layouts`,
`test_keyvalues`, `test_json`, `tests/unit/game/storage`) run with
`339 passed, 1 skipped, 12 deselected` in 1.68 s.

### Tools, scripts and docs

None of the 182 Goose tools, 38 shell scripts or 27 docs are ported to Blood.
Two Blood-specific tools are added:

- `tools/blood/setup-toolchain.sh` — reproducible download/unpack of Blood
  0.0.28 and Clang/lld 18.1.3 into `.cache/blood-toolchain/`, writes
  `tools/blood/blood` and `tools/blood/clang`.
- `tools/blood/parity.py` — runs Python and Blood `table export`/`table find`
  and compares bytes, exit codes and errors.

## 3. Output parity evidence

`python3 tools/blood/parity.py` against the built Blood binary, on
`tests/fixtures/minimal_data` with `ItemClasses`:

| Case | Bytes | SHA-256 prefix | Result |
|---|---:|---|---|
| default | 95,008 | `d377eefb4088d8a6` | identical |
| `--compact` | 25,795 | `b5474bcbc7889ff4` | identical |
| `--virtual-fields` | 95,038 | `fe4ba8b583838ae0` | identical |
| `--ascii` | 95,008 | `d377eefb4088d8a6` | identical |
| `--objects --record-length` | 148,886 | `ed0d6e666a94fc69` | identical |
| `--objects --compact` | 76,357 | `d15eb300fe6e233f` | identical |
| `--objects --record-length --compact` | 76,377 | `19ead7244d93d68c` | identical |
| `--objects --ascii` | 148,856 | `eb1befb0b3b6eb18` | identical |
| all flags + `--compact` | 76,397 | `378cc65bb9c2d621` | identical |

`table find itemclasses.dat --game 1` prints `ItemClasses.dat`; `table find
IndexableMonsterMods` prints `IndexableMonsterMods.dat`; `--patch 0.5.5.10`
prints nothing; `--game 1 --patch 0.5.5.10` exits 2 with the Goose message;
missing table exits 1 with `Error: Table "ItemClasses.dat" not found. Looked
for: ...`. The Python `table find` path delegates to a native Goose binary
that cannot be built on this machine, so `table find` is compared against the
Goose test contracts instead. Fixture export was compared byte for byte
against `.venv/bin/python -m pypoe table export`.

**Not verified:** full Goose CLI output (Goose build fails here: missing
`unicode/ustring.h` from libicu-dev, and other C development headers). The
Goose test suite and Goose CLI were not run; the Python original is the oracle.
`tools/blood/parity.py` covers `table export`/`table find` only; the other
ported format modules are checked by Blood unit tests that reproduce Goose and
Python fixture vectors, not by a separate differential script.

## 4. Size and cost

Rough tokens are bytes / 4 (a coarse estimate, same method for each side).
Production excludes `*_tests.blood` and Goose test/helper files.

| Code | Files | Physical lines | Code lines | Rough tokens |
|---|---:|---:|---:|---:|
| Blood production | 30 | 6,521 | 6,005 | 60,839 |
| Blood tests | 18 | 2,908 | 2,741 | 31,432 |
| Blood total | 48 | 9,429 | 8,746 | 92,271 |
| Goose production, same four directories (`formats`, `game`, `storage`, `tables`) | 29 | 4,572 | 4,292 | 49,199 |
| Goose tests in those directories | 12 | 1,351 | 1,293 | 13,859 |
| Python oracle (`game/formats`, `game/storage`, `table_export/json.py`) | 19 | 6,416 | 5,310 | 58,293 |
| Python oracle tests (selected) | 18 | 4,915 | 4,177 | 46,310 |

Blood production is about 1.43x the Goose line count for the same directories
(more explicit types, owned values, no arena/out-params, runtime data reads and
extra CLI code), and its test code is 2.15x Goose's. The Blood slice covers only
part of those Goose directories' behavior (for example no bundle index or
parquet), so this is not a like-for-like "whole port" size comparison.

### Timings on this shared VM (4 cores, 7.8 GiB)

| Operation | Time |
|---|---|
| Blood warm `check` | 5.7 ms median (5.2–6.0 ms, 5 runs) |
| Blood clean `check` (fresh `--db DIR` store) | 0.64 s |
| Blood warm `test` (97 tests, cached) | 0.53 s median (3 runs) |
| Blood clean `test` (97 tests, debug, fresh `--db`) | 1.85 s |
| Blood warm `build --release` (no edits) | 20.7 ms median (one 939 ms outlier) |
| Blood build after edits | about 6.4 s wall (one edit-build observed) |
| Blood clean `build --release` (fresh `--db`) | 0.93 s |
| Blood binary size | 706,976 bytes |
| Blood `table export` fixture run | 3.3 ms median |
| Python `table export` fixture run | 273.8 ms median |
| Python pytest selected suites (340 cases) | 1.68 s |
| Goose `goose check` | `game.goose` 62.3 ms ok; `main.goose` 11.0 s ok; `table_json.goose` 9.3 ms and `keyvalues.goose` 22.6 ms fail standalone (missing module context) |
| Goose build | blocked: `unicode/ustring.h` and other dev headers missing |

## 5. Where Blood stands against Goose for this port

**Easy in Blood:** typed enums and structs for DAT kinds/cells, `Option`/`Result`
and `?` for parse errors, exhaustive `match`, service injection for the file
system and stdio in tests (`provide { std.sys.Host }` / `MemFs`), zero-cost
slices, fast incremental checks (9 ms) and quick release builds. Byte formatting
and UTF-8/UTF-16 handling are pleasant. Property tests and shrinking are
available though not used yet for these fixtures.

**Hard or missing in Blood:**
- No compile-time `embed_file`: data files are read at runtime from `blood/data/`.
- No imports; every cross-module call uses its full namespace path. Long names
  and no default arguments/overloads make ported code verbose; Goose helpers
  were renamed (`lookup_text`/`lookup_int`, etc.).
- No C FFI without changing `package.blood`; the MagickWand codec stays a
  callback. The Ooz/Kraken decoder used by bundle storage has no Blood package,
  blocking bundle/GGPK indexed reads.
- Borrow/lifetime rules for returned `str` views required owning copies in
  places; structs own bytes where Goose uses borrowed slices and arenas.
- `blood lint` initially reported 92 `unwired_export` and 5 `clone_in_loop`
  warnings because the full CLI is not ported yet. Unwired helpers were made
  `priv`; 43 public method wrappers/API entry points remain and
  `blood/blood-lint.json` allows `unwired_export` and `clone_in_loop`. With
  that, `blood lint` exits 0 and leaves 51 advice-level notes
  (`needless_clone`, `manual_for_else`, `bool_param_flag`, `unmarked_copy`,
  `clone_then_clear`).

**Goose strengths still ahead:** the full application is already there
(65k lines, 224 test files, benchmark and maintainer tools), its data stack and
arena model fit the binary formats well, and it has `embed_file`, C adapters
and a mature test framework. Its full build needs system dev libraries this
machine does not have.

**Verdict:** Blood is a credible language for this port on the data/format/CLI
core: the ported slice is small, strict, fast to check, and byte-identical to
Python. It is **not yet a replacement for `refactor/goose`**; reaching parity
means porting the remaining ~58k Goose lines and the `goose-test`-style suites,
plus a bundle-index/Ooz and image-codec FFI path.

## 6. Reproduce

```sh
bash tools/blood/setup-toolchain.sh
cd blood
../tools/blood/blood check
../tools/blood/blood lint
../tools/blood/blood test
../tools/blood/blood build --release -o ../.cache/pypoe-blood
cd ..
python3 tools/blood/parity.py
```

## 7. Open items for Fábio

1. Confirm scope: continue to the remaining modules (largest: `maintainer`,
   `profiling`, `gems`, `release`, `knowledge`, `bench`) or stop at the core
   slice and record it as a trial.
2. For Goose-vs-Blood CLI comparison, provide a machine with `libicu-dev` and
   the other C development headers (or a prebuilt Goose binary).
3. For indexed bundle tables, decide whether to add a C/FFI Ooz decoder or a
   Blood port of the bundle codec.
4. Decide whether `goose-test` suites should be migrated one-for-one to Blood
   tests or whether Python + native Blood tests remain the parity oracle.
