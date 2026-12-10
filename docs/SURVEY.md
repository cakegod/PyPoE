# PyPoE survey and baseline

Date: 2026-12-10  
Base commit: `f29af416946b58a11250b861b88e8416382bb467` (`dev`)  
Working branch: `fix/survey`  
Push rule: the remote is authoritative. At the start of every turn run `git fetch origin fix/survey` and `git reset --hard origin/fix/survey`. This VM has no saved HTTPS credentials. App-created commits get new SHAs; a temporary SSH deploy key pushes the local commits unchanged. Reset before work either way.  
Environment: Ubuntu 24.04, Python 3.12.3, Poetry 1.8.5. No Python 3.11
interpreter is installed in this cloud VM. `pyproject.toml` allows `^3.11`, so
3.12.3 is inside the declared range. CI and the README still target 3.11. The
difference is a risk, not a proven cause of any failure below.

The fork is identical to upstream `dev`: GitHub compare reports `identical`,
0 commits ahead and 0 behind.

## Data source: what actually works

The README says the Docker image reads from `patchcdn.pathofexile.com`. That
host does not work from this cloud VM:

- `patchcdn.pathofexile.com` resolves to `cds.f8x6e5e6.hwcdn.net`, and that
  name returns NXDOMAIN from both Cloudflare and Google DNS.
- `patch.pathofexile.com:12995` (the patch server) refuses the connection from
  this VM. The 15 patch server test errors below come from that.

The current CDN host is `patch.poecdn.com`. The live patch was `3.30.0.6`,
taken from the `0xC9C3/poe_patch_server_check` release tag. This URL works:

```text
https://patch.poecdn.com/3.30.0.6/Bundles2/_.index.bin
```

Size: 75,395,766 bytes. It is a raw `_.index.bin` bundle, not a gzip file.

`FileSystem` already reads a local directory with this layout:

```text
/tmp/poedata/
  Bundles2/_.index.bin
  Bundles2/Folders/2/data.datc64.bundle.bin
  ...
```

The `ggpk_path` config value points at `/tmp/poedata`. No reader change was
needed. The survey downloaded the index and four bundles for the baseline tables:

```text
Bundles2/Folders/2/data.datc64.bundle.bin   BaseItemTypes
Bundles2/Folders/6/data.datc64.bundle.bin   ItemClasses
Bundles2/Folders/4/data.datc64.bundle.bin   SkillGems
Bundles2/Folders/5/data.datc64.bundle.bin   Stats
```

A fifth bundle, `Bundles2/Folders/D/data.datc64_1.bundle.bin`, was downloaded
for the join test. It holds `Mods.datc64` and is not part of the baseline.
Total download: about 77 MB.

**What it takes to make this repeatable:** a small fetcher, about 60–100 lines.
It must:

1. Get the live patch version. The patch server is blocked here, so the fetcher
   needs a `--patch` argument or a public version source.
2. Download `Bundles2/_.index.bin`.
3. Parse the index and find the bundle for each wanted `.datc64` file.
4. Download only those bundles.

This is the first fix. Without it, every dat test skips and no export can be
checked in CI. It is not in the library reader. Data access works, but the
index cost below is real.

## Repeatable data cache

`scripts/fetch_poe_data.py` downloads the index and the bundles for a table
list. It writes a manifest with the SHA-256 of every file. A second run checks
the manifest and skips the network. `--check` only verifies the cache.

```bash
.venv/bin/python scripts/fetch_poe_data.py --patch 3.30.0.6
.venv/bin/python scripts/fetch_poe_data.py --check
.venv/bin/python scripts/fetch_poe_data.py --force   # download again
```

The default cache is `.cache/pypoe/<patch>`. The path used in this workspace:

```text
/workspace/chats/495bd5c5638f1e86d0f607dd/repo/.cache/pypoe/3.30.0.6
```

Measured on a deleted cache:

| Item | Value |
|---|---:|
| Patch | 3.30.0.6 |
| Files | 5 (index + 4 bundles) |
| Download | 73.9 MiB |
| Fetch time | 7.6 s |
| Second run | 1 s, no download |
| Verify | each bundle is decompressed and each table offset is checked |

`tests/test_data_cache.py` builds the cache only when `Bundles2/_.index.bin`
is missing, then parses all four tables and checks their row counts. On a
cleared cache the test took 16.7 s, including the fetch.

## Test suite truth

Fresh checkout, exact README command:

```text
pytest -s -v .
```

Result: **collection error, exit 2, 0 tests run**.

```text
tests/PyPoE/cli/exporter/wiki/parser/test_wiki_item_parser.py:233:
AttributeError: type object 'ItemsParser' has no attribute
'_SKILL_ID_TO_PROJECTILE_MAP'
```

The test refers to a constant that no longer exists. Because collection stops,
the project's own test command proves nothing today.

To get counts, the survey excluded that one file:

```text
pytest -s -v . --ignore=tests/PyPoE/cli/exporter/wiki/parser/test_wiki_item_parser.py
```

| Result | Count |
|---|---|
| Passed | 354 |
| Failed | 39 |
| Skipped | 1,488 |
| Errors | 15 |
| Time | 3.98 s |

### Failures by cause

| File | Failed | Cause |
|---|---:|---|
| `tests/PyPoE/poe/file/test_dat.py` | 18 | Test specifications call `Specification({...})`, but the constructor now requires `sequel` first. Every test spec is empty. |
| `tests/PyPoE/poe/file/test_translations.py` | 15 | The test passes one scalar value for a one-tag case. `get_translation` expects a list or dict, so it sees no value for the tag and returns no string. |
| `tests/PyPoE/poe/sim/test_mods.py` | 3 | `DatRecord.__eq__` reads `other.parent`. The test fake `DatRecordOverride` has no `parent`, so comparison raises `AttributeError`. |
| `tests/PyPoE/cli/exporter/wiki/test_parser.py` | 3 | `make_inter_wiki_links` does not link the word “level”, but the tests expect `[[Level|level]]`. |

The 15 errors are all in `tests/PyPoE/poe/test_patchserver.py`. Each one is a
connection error to the patch server. The tests have no skip guard for an
offline or filtered network.

`test_load()` in `test_dat.py` is also collected as a test and returns a value.
Pytest 7 warns that this will be an error in a future version.

### Skips

| Reason | Count |
|---|---:|
| `Path of Exile installation not found.` | 1,481 |
| Explicit skips, temp dir missing, empty parameter set | 7 |
| **Total** | **1,488** |

Agent note: the conftest fixture is correct for a machine with a game install.
It is the only path today, and it hides almost the whole data layer in CI.

## Lint and format

| Check | Result |
|---|---|
| `flake8` | 288 findings, all under `PyPoE/ui/`. Non-UI code (`PyPoE/cli`, `PyPoE/poe`, `PyPoE/shared`, `tests`) is clean: 0 findings. |
| `black --check .` | 2 files would change: `PyPoE/cli/exporter/wiki/parsers/maps.py` and `PyPoE/poe/file/translations.py`. |
| `mypy` | Not installed and not configured. Not a project gate. |

No Python 2 leftovers were found (`iteritems`, `xrange`, `basestring`,
`unicode()`, `raw_input`, `except X, e`). There is one bare `except:` in
`PyPoE/poe/patchserver.py:1230`; it is in a debug example, not on the export
path.

## CLI behaviour before the export fix

All runs used `.venv/bin/pypoe_exporter`. A fresh config means a new empty
`HOME`, so the config file is `$HOME/.PyPoE/exporter.conf`.

| Command | Exit | Result |
|---|---:|---|
| `HOME=$(mktemp -d) pypoe_exporter --help` | 0 | Prints full usage. **Fresh config does not break help.** |
| invalid `version = nope`, then `--help` | 0 | Still prints usage. |
| `config set version 8` | 0 | Works, value is stored. |
| `config set version GENERATED` | 0 | Works. This is the command from the README. |
| `config set version stable` | 255 | One raw line: `ValidateError: The value is neither an integer or a valid VERSION attribute`. Lowercase name is rejected. |
| `pypoe_exporter nosuchcommand` | 2 | Argparse error. Good. |
| `pypoe_exporter dat json` (no target) | 2 | Argparse error. Good. |
| `dat json /tmp/slice_cli.json --files BaseItemTypes.dat ItemClasses.dat` | 0 | **Writes 2 bytes (`[]`).** Log says `Skipping "Data/BaseItemTypes.dat64" (missing)`. |
| `dat json /tmp/unknown.json --files NoSuchTable.dat` | 0 | Writes `[]` and exits 0. |

Two real CLI defects:

1. `DatExportHandler._read_dat_files` builds `Data/<name>64`
   (`handler.py:128`). Current bundles are named `<name>c64`. The command
   silently exports nothing and reports success.
2. An unknown or missing table is removed from the list and the export still
   exits 0 (`handler.py:132-143`). A typo is indistinguishable from success.

After the export fix:

| Command | Exit | Result |
|---|---:|---|
| `dat json ... --files BaseItemTypes.dat ItemClasses.dat` | 0 | 5,775 rows; 5,331,072 bytes; SHA-256 `84d8fee2…` |
| `dat json ... --files NoSuchTable.dat` | 1 | `Table(s) not in the specification: NoSuchTable.dat`; no output file |
| `dat json ... --files AbyssBossLifeScalingPerLevel.dat` | 1 | Names the three candidate paths and `/tmp/poedata`; no output file |
| four-table export from the cache | 0 | 30,286 rows; SHA-256 matches the survey baseline exactly |

## Baseline export

This baseline predates the export fix. Before that fix the CLI could not produce the
slice, so the baseline calls the same reader and JSON structure directly:
`FileSystem`, `DatFile(..., use_dat_value=False, x64=True)`, then
`json.dump(indent=4, ensure_ascii=False)`. The CLI now produces the same bytes.

Patch: 3.30.0.6, generated specification, language English, config
`version = 8` (`GENERATED`).

| Table | File bytes | Rows | Parse time |
|---|---:|---:|---:|
| `BaseItemTypes.dat` | 2,990,610 | 5,670 | 0.14 s |
| `ItemClasses.dat` | 22,081 | 105 | <0.01 s |
| `SkillGems.dat` | 150,800 | 860 | 0.01 s |
| `Stats.dat` | 4,590,031 | 23,651 | 0.24 s |
| **Total** | 7,753,522 | **30,286** | 0.39 s |

Output: 17,062,912 bytes (16.3 MiB), 30,286 rows.

Three runs:

| Run | Wall time | Peak RSS |
|---|---:|---:|
| 1 | 8.71 s | 1,419,216 KB |
| 2 | 8.34 s | 1,419,304 KB |
| 3 | 8.05 s | 1,419,340 KB |
| **Median** | **8.34 s** | **1,419,304 KB (1.35 GiB)** |

Output SHA-256 was identical in all three runs:
`dc9d62c62345d4fb0eb6a1d33a14dba48ab52bc33d7f6f80dcd0ab10e7c9098a`.

Where the time and memory go:

| Stage | Time | Peak RSS after stage |
|---|---:|---:|
| Python + imports | — | 32 MB |
| Load generated spec | 0.02 s | 36 MB |
| `FileSystem("/tmp/poedata")` | **6.90 s** | **1,430 MB** |
| Read + parse 4 tables | 0.39 s | — |
| Dump 17 MB JSON | 0.23 s | 1,419 MB (peak) |

### Relation path not measured

The survey tried `RelationalReader` on `BaseItemTypes.datc64`. It loaded ten
related tables and then stopped because `ModType.datc64` lives in a bundle that
the four-table slice does not include. Catching that would cascade through more
relation tables and more bundles.

So this survey does **not** measure the join path, repeated `build_index()`
calls, or repeated decompression of a shared bundle. They stay unranked. The
plan targets the measured index cost first, then instruments the join path with
full data. Do not change relation caching without that measurement.

The fixed cost is the index. `Index.read()` builds a `FileRecord` object for all
**3,013,598 files** and 48,469 bundles before the first table is read. This is
83% of the wall time and nearly all the memory for a small slice. The 7 s
cost is paid before any table is read, so one table pays it too.

This measurement is for a small slice. A full export will pay the same fixed
cost once. The fix is still worth it: it is the difference between a 1-second
and an 8-second command, and it removes a 1.4 GB floor.

## Index profile and compact index (2026-12-10)

The four-table export uses the cache at `.cache/pypoe/3.30.0.6`. The baseline
was measured before the index change with the same scripts. The `Index` run
loads only the index; the export runs the four-table CLI.

Baseline index, by stage:

| Stage | Time | RSS after | Peak RSS |
|---|---:|---:|---:|
| Read index bundle | 0.082 s | 99 MB | 171 MB |
| Decompress index | 0.156 s | 127 MB | 223 MB |
| Parse 48,469 bundles | 0.049 s | 141 MB | 223 MB |
| Parse 3,013,598 file records | **5.010 s** | 939 MB | 975 MB |
| Parse 88,765 directories | 0.066 s | 964 MB | 975 MB |
| Read directory bundle | 0.051 s | 992 MB | 1,026 MB |
| Decompress directory bundle | 0.210 s | 1,047 MB | 1,124 MB |
| Build 3,013,598 path lists | **1.899 s** | **1,390 MB** | 1,390 MB |
| **Total** | **7.687 s** | 1,293 MB final | **1,375 MB** |

Baseline object cost, measured with `sys.getsizeof` after the read:

| Item | Bytes each | Count | Total |
|---|---:|---:|---:|
| `FileRecord` object | 88 | 3,013,598 | 265 MB |
| File hash integer | 36 | 3,013,598 | 108 MB |
| File offset integer | 28 | 3,013,598 | 84 MB |
| File size integer | 28 | 3,013,598 | 84 MB |
| `files` dict table | — | — | 168 MB |
| Raw index bytes | 101,050,388 | 1 | 101 MB |
| Path bytes | — | 3,013,598 | 290 MB |
| Path list pointers | — | 88,765 lists | 32 MB |
| Directory and bundle objects | — | 137,234 | 13 MB |
| **Accounted** | | | **1,145 MB** |

The rest of the 1,293 MB resident set is interpreter and allocator overhead.
The peak is 1,375 MB. That is about 456 bytes per indexed file.

After the change:

| Stage | Time | RSS after | Peak RSS |
|---|---:|---:|---:|
| Read index bundle | 0.077 s | 100 MB | 172 MB |
| Decompress index | 0.152 s | 127 MB | 222 MB |
| Parse 48,469 bundles | 0.048 s | 140 MB | 222 MB |
| Parse 3,013,598 compact file rows | **0.550 s** | 198 MB | 222 MB |
| Parse 88,765 directories | 0.073 s | 222 MB | 224 MB |
| Read compressed directory bundle | 0.038 s | 252 MB | 286 MB |
| Build the hash lookup | **1.085 s** | 251 MB | 286 MB |
| **Total** | **2.023 s** | 251 MB final | **286 MB** |

Median of three runs with the same scripts: index **2.077 s**, final RSS
**251.3 MB**, peak RSS **286.3 MB**. Whole export: **5.032 s**, peak RSS
**363.0 MB**. The export was 12.779 s and 1,430.2 MB with the same command
before the change.

The file table now uses four arrays: hash (8 bytes), bundle index (4), offset
(4) and size (4) = 20 bytes per file. An open-address table of 8,388,608 slots
costs another 96 MB. Records are built only when `get_file_record()` is called.
The directory paths are not decoded at load: the compressed directory bundle
stays in memory and is decompressed on the first `paths`, `path` or `files`
call. This is why the index no longer pays the 1.9 s path cost or the 322 MB
path cost on normal exports. A caller that lists every path still pays both.

The trade is explicit: the lookup table uses 96 MB to keep the lookup build at
1.1 s. A 4,194,304-slot table would use 48 MB but add about 0.7 s of probing.
The current choice keeps the index just under 300 MB peak and just over 2 s.

### Equality proof

- Every indexed path, size and offset: 3,013,598 rows.
  `sha256(sorted(path + NUL + uint64 size + uint64 offset))` is
  `8c18ca934d6fb37a833c3360259de4996d15f6dcc0831b85c640668c01aa506e`
  before and after.
- Four-table JSON: SHA-256
  `dc9d62c62345d4fb0eb6a1d33a14dba48ab52bc33d7f6f80dcd0ab10e7c9098a`
  before and after. `cmp` reports the files byte-identical.
- The path proof itself materialises all 3M paths. It takes about 50 s and
  raises RSS to about 1.3 GB. That cost belongs to the proof, not to the index
  or the export.

## Suite triage (2026-12-10)

The first run stopped in collection. After the repairs below, `pytest -q` reports
**397 passed, 0 failed, 1,548 skipped, 3 xfailed, 0 errors**. The 3 xfails are
the wiki links left for Fábio.

No failure came from a moved game table, column or id. The dat and translation
tests use local fixtures; the patchserver tests need a live server.

| File | Test(s) | Error | Verdict | Evidence |
|---|---|---|---|---|
| `test_wiki_item_parser.py` | `TestBaseParser` collection | `AttributeError: _SKILL_ID_TO_PROJECTILE_MAP` | stale test | `ItemsParser` has no projectile map. The mapping no longer exists, so the auto-add line was removed. |
| `test_parser.py` | `test_interwiki_linker` (3) | expected `[[Level|level]]`, `[[Stun Support|level 6 Stun]]`, `[[Faster Casting Support|level 10 Faster Casting]]` | stale test, xfail pending Fábio | `_inter_wiki_map` has a `Stun` link but no `Level` or `Faster Casting` entry. The three cases are xfail with the exact expected and actual text in the reason. |
| `test_dat.py` | `test_dat_file` | `KeyError: 'TestSpec.dat'` | stale test | `dat_testspec.py` used `Specification({...})`; the constructor needs `Specification(1, {...})`. |
| `test_dat.py` | `test_validation_errors` (8) | `DID NOT RAISE` | stale test | The 8 validation fixtures used the same old constructor. All 13 specification fixtures now pass `1`. |
| `test_dat.py` | `test_runtime_missing_specification` | `TypeError: missing specification` | stale test | `DatFile` requires a specification in `dev` as well. The test now passes `specification=None`. |
| `test_dat.py` | `test_runtime_rowsize_mismatch` | `DID NOT RAISE` | stale test | The fixture spec was 4 bytes, data rows were 24. `DatReader` raises only when the spec is larger (`cast_size > table_record_length`); the fixture is now 28 bytes. The new smaller-spec test proves the accepted side. |
| `test_dat.py` | `test_runtime_missing_foreign_key[runtime_missing_foreign_key1.py]` | duplicate `specification` keyword | stale test | The test put the spec in `read_options`. It now passes `specification` to the constructor. |
| `test_dat.py` | `test_runtime_missing_foreign_key[runtime_missing_foreign_key2.py]` | `DID NOT RAISE` | code defect | A missing key returns an empty `IndexResult`, which is false. `_set_value` now raises `KeyError` and reports the missing foreign key. |
| `test_dat.py` | `test_relations[True]`, `test_enums[True]` | `int has no attribute is_pointer` | code defect | `get_file` passed the dereferenced `row[key]`; `_dv_set_value` needs the raw `row[index]`. Fixed. |
| `test_dat.py` | `test_relations[False]`, `test_enums[False]`, `test_getitem` | duplicate `specification` keyword | stale test | Same `read_options` API misuse; moved the spec to the constructor. |
| `test_translations.py` | `test_get_translation_simple[tags0]`, `test_reverse_translation_simple[tags0]` | empty result | code defect | The `no_description` regex used `\s*` and consumed the following `description` token. It now uses spaces and tabs only. tags0 also needed the tuple-to-list test fix below. |
| `test_translations.py` | `test_get_translation_simple[tags1-9]` (9) | empty result, `TranslationWarning` | stale test | The tests passed a tuple `(1,)`; `get_translation` accepts a list or dict. The test now passes `list(values)`. |
| `test_translations.py` | `test_functionality` (4) | empty result | code defect | Same swallowed first `description` block; fixed by the regex change. |
| `test_mods.py` | `TestGetModFromId::test` | `AttributeError: parent` | stale test | `DatRecordOverride` did not set `parent` or `rowid`; added both. |
| `test_mods.py` | `test_domain_and_generation_type` | expected one record, got `[]` | stale test | The fake used `GenerationTYpe`; the field is `GenerationType`. The function returns a list, so the test expects `[record]`. |
| `test_mods.py` | `test_level` | expected a level 50 mod at level 30 | stale test | `30 < 50` correctly excludes it. The test now uses level 50 and expects both eligible prefixes. |
| `test_patchserver.py` | 15 tests | `ConnectionRefusedError` | stale test | The tests have no skip guard for a filtered network. The fixtures now skip on `OSError`; 15 skipped. |

## Data seam and skip audit (2026-12-10)

The suite now reads `PYPOE_DATA_DIR` first. It must point at a directory that
contains `Bundles2/_.index.bin`. If the variable is unset or the index is
missing, the skip says exactly what to set. The install check is still the
fallback when the variable is unset. `tests/conftest.py` calls `setup_config()`
only once, so a test that loads the config cannot make later fixtures fail with
`Duplicate key: version`.

Without data: **397 passed, 1,548 skipped, 3 xfailed, 0 failed, 0 errors**.
With `PYPOE_DATA_DIR=.cache/pypoe/3.30.0.6`: **397 passed, 1,477 failed,
67 skipped, 3 xfailed, 4 errors**.

All 1,481 tests that skipped for missing data now run. **0 of them pass, 1,477
fail, and 4 error.** The 397 passes are the existing core tests plus the two
new minimal-fixture tests.

The 1,481 outcomes group as follows:

| Count | Test | Cause |
|---:|---|---|
| 999 | `test_data.py::test_definitions` | Stale test API: `DatFile(name)` has no `specification` argument. |
| 472 | `test_data.py::test_uniqueness` | Cache has 4 table bundles; every other table raises `FileNotFoundError` (for example `Data/AbyssObjects.dat`). |
| 1 | `test_data.py::test_missing` | Index `Data/` contains two tables that the generated spec does not list: `languages.dat` and `mat_table.dat`. |
| 3 | `test_ggpk.py::TestDDSExtract` | Cache has no texture assets: `Adventurer.bundle.bin`, `Tiny.bundle.bin`, and a reference slice outside the cached bundle. |
| 1 | `test_psg.py::test_psg` | Missing `Data/PassiveSkills.dat`. |
| 1 | `test_stat_filters.py::test_stat_filter_file` | Missing `Metadata/StatDescriptions/skillpopup_stat_filters.txt`. |
| 3 errors | `test_translations.py::TestTranslationResults` | Missing `Bundles2/Folders/C/data.datc64.bundle.bin` for `ClientStrings.dat64`. |
| 1 error | `test_parser.py::TestTagHandler::test_handlers` | `struct.error` while casting a pointer in the cached `BaseItemTypes.dat64`; not a missing-bundle error. |

The 67 remaining skips are unrelated: 19 patch-server tests with no live
server, 45 item-parser tests with no exporter temp directory, 2 parser tests
with no temp directory, and 1 empty translation parameter set.

### Minimal no-download fixture

`tests/fixtures/minimal_data/` contains one real table:

- `Data/ItemClasses.datc64`, **22,081 bytes**, 105 rows.
- Source: Path of Exile 3.30.0.6, bundle
  `Bundles2/Folders/6/data.datc64.bundle.bin`.
- Extracted with `FileSystem.get_file("Data/ItemClasses.datc64")`.
- No index and no GGPK; `FileSystem` falls back to the file on disk.

`tests/test_minimal_data.py` checks the reader and generated specification, and
runs the real `JSONExportHandler` against this directory. Both tests pass with
no download. `README.md` in the fixture directory records the source.

## Confirmed defects, in order of value

1. **DAT export is silently broken on current bundles.** Exit 0, `[]` output.
   Extension mismatch. A typo also exits 0.
2. **No usable data path without a local install.** The documented CDN host is
   dead; the patch server port is blocked; `FileSystem` cannot read HTTP. A
   fetcher is needed. The reader itself works.
3. **The bundle index had a 6.9 s / 1.4 GB fixed cost.** All 3M file records
   were built before the first table is read. Fixed: 2.08 s / 286 MB peak, same
   paths and same four-table hash.
4. **The test suite cannot collect.** One stale attribute reference stops the
   run. After a workaround, 39 fail and 15 error.
5. **Test specifications are stale.** They miss the new required `sequel`
   argument, so 18 dat tests exercise empty specs.
6. **Translation tests pass the wrong value shape.** 15 failures; the library
   warns that the tag has no value.
7. **The `DatRecordOverride` test fake is incomplete.** 3 failures; it has no
   `parent` or `rowid`.
8. **The “level” interwiki expectation is unresolved.** 3 failures; the test and
   the mapping disagree, and the intended output is not documented.
9. **Patch server tests are not marked as integration.** 15 errors on any
   filtered network.
10. **`DatRecord[0]` emits a false warning.** Normal integer access prints
    “Cell 0 of a DatRecord row has been requested”. It was meant for the old
    `index[col][val][0]` shape.

## Fix plan

### 1. Add a CDN bundle fetcher for tests and local export — done

`scripts/fetch_poe_data.py` downloads the index and specified bundles to
`.cache/pypoe/<patch>`, writes a SHA-256 manifest, verifies each bundle, and
skips the network on the next run. `tests/test_data_cache.py` fetches only when
the index is missing, then parses four tables. Proof: 73.9 MiB, 7.6 s, and the
four-table hash is unchanged.

This does not make the old `tests/test_data.py` pass. Those tests call
`DatFile()` without a specification and still need the test-suite work in item
4. The cache test is the working no-install path today.

### 2. Fix the DAT export path and make it fail closed — done

Done in the export fix commit. It resolves `.datc64`, `.dat64` and `.dat`; a named table
that is absent exits 1 with the candidates and root; a zero-row table stays a
table with `data: []`. The four-table CLI hash matches the survey.

### 3. Make the bundle index lazy — done

Type: speed and memory.  
Evidence: 6.90 s and 1.43 GB before the first table; 83% of wall time.  
Risk: medium. `FileSystem` and `RelationalReader` rely on `index.files`,
`index.directories` and `get_file_record()`. Keep those interfaces. Build
records only for the requested path, or store a compact path map.  
Proof: same slice under 2 s and under 300 MB, with the baseline SHA-256
unchanged.

Result: index median 2.077 s, 251.3 MB resident, 286.3 MB peak. File records
are four arrays plus an open-address lookup; directory paths are decoded on
demand. The four-table hash and the sorted path/size/offset hash are unchanged.
See the profile section above for the stage numbers and the explicit 96 MB
lookup-table trade.

### 4. Give the test specifications the `sequel` argument

Type: test defect.  
Evidence: 18 failures; `Specification({...})` treats the dict as `sequel` and
leaves the spec empty.  
Risk: low. Thirteen test spec files need `Specification(1, {...})`.  
Proof: `test_dat.py` goes from 18 failures to 0, and the same tests validate
the invalid-spec cases again.

### 5. Repair the test collection error

Type: test defect.  
Evidence: `_SKILL_ID_TO_PROJECTILE_MAP` no longer exists.  
Risk: low. Remove the stale references or read the current map.  
Proof: `pytest --collect-only -q` exits 0.

### 6. Pass one value as a list in the translation tests

Type: test defect.  
Evidence: 15 failures with `TranslationWarning: tag ... not present in supplied
values (1,)`.  
Risk: low. Pass `[v]` or a dict for the single-tag case.  
Proof: `test_translations.py` goes from 15 failures to 0.

### 7. Fix the `DatRecordOverride` test fake

Type: test defect.  
Evidence: 3 `test_mods` failures, `DatRecordOverride` has no `parent`.  
Risk: low. The fake never calls `DatRecord.__init__`, so production equality is
not the right target. Give the fake a `parent` stub and a `rowid`, or compare
rowid in the test. Do not weaken `DatRecord.__eq__` for real records.  
Proof: `test_mods.py` passes and `DatRecord.__eq__` is unchanged.

### 8. Resolve the “level” interwiki expectation

Type: test or product mismatch, not yet proven as a defect.  
Evidence: 3 `test_parser` failures; output keeps plain “level” where the test
expects `[[Level|level]]`. `_inter_wiki_map` has no `Level` entry, and the last
parser change removed support-gem links. The test may be stale.  
Risk: low, but it changes wiki text if the product is wrong.  
Proof: decide the intended output first. Then either add the mapping and check a
sample page diff, or update the three tests. Do not change wiki output blind.

### 9. Mark patch server tests as integration tests

Type: test reliability.  
Evidence: 15 errors, all connection failures to port 12995.  
Risk: low. Skip with a clear reason when the server is unreachable, or use a
local fixture.  
Proof: the unit suite reports 0 errors and lists the integration tests as
skipped.

### 10. Warn only for the old index shape, not for `row[0]`

Type: defect, low impact.  
Evidence: `DatRecord[0]` warns on every normal integer access.  
Risk: low. Check the access shape instead of `item == 0`.  
Proof: a test that `row[0]` is silent and `index[col][val][0]` still warns.

## Deliberately out of scope

- The Qt/QML GUI. Upstream marks it deprecated and broken. All 288 flake8
  findings are there.
- The generated specification data and `pypoe_schema_import`. Large, generated,
  and not the cause of the measured cost.
- The wiki write path, login and `poe2wiki` duplication. No wiki write is part
  of this work.
- A repository-wide `black` run. Only two files differ; keep that as a separate
  style commit so the behaviour diff stays readable.
- Dead Python 2 code. None was found.
- Streaming JSON and relation-index caching. The current numbers do not show
  them as the bottleneck. Instrument them after fix 3; do not change them
  blind.

## What is not a defect

The earlier hypothesis that a fresh config breaks `--help` is wrong. Both an
empty config and an invalid config print help and exit 0. The command is:

```text
HOME=$(mktemp -d) .venv/bin/pypoe_exporter --help
```

Exit code: 0. No fix is needed.

Bad subcommands and a missing positional argument already exit 2 with a clear
argparse message.

## Reproduce

```bash
git switch fix/survey
poetry install

# suite, first run (stops at collection)
poetry run pytest -s -v .

# suite with the known collection error excluded
poetry run pytest -s -v . \
  --ignore=tests/PyPoE/cli/exporter/wiki/parser/test_wiki_item_parser.py

poetry run flake8
poetry run black --check .

# data
mkdir -p /tmp/poedata/Bundles2
curl -o /tmp/poedata/Bundles2/_.index.bin \
  https://patch.poecdn.com/3.30.0.6/Bundles2/_.index.bin
for p in Folders/2/data.datc64.bundle.bin \
         Folders/6/data.datc64.bundle.bin \
         Folders/4/data.datc64.bundle.bin \
         Folders/5/data.datc64.bundle.bin; do
  mkdir -p "/tmp/poedata/Bundles2/$(dirname "$p")"
  curl -o "/tmp/poedata/Bundles2/$p" \
    "https://patch.poecdn.com/3.30.0.6/Bundles2/$p"
done

.venv/bin/pypoe_exporter config set ggpk_path /tmp/poedata
.venv/bin/pypoe_exporter config set version GENERATED
```

Baseline script (`/tmp/bench_export.py`):

```python
import hashlib, json, resource, sys, time
from PyPoE.poe import constants
from PyPoE.poe.file.dat import DatFile
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification import load

TABLES = [
    ("BaseItemTypes.dat", "Data/BaseItemTypes.datc64"),
    ("ItemClasses.dat", "Data/ItemClasses.datc64"),
    ("SkillGems.dat", "Data/SkillGems.datc64"),
    ("Stats.dat", "Data/Stats.datc64"),
]
out_path = sys.argv[1]
t0 = time.perf_counter()
spec = load(version=constants.VERSION.GENERATED)
fs = FileSystem("/tmp/poedata")
out = []
for name, path in TABLES:
    df = DatFile(name, spec)
    df.read(file_path_or_raw=fs.get_file(path), use_dat_value=False, x64=True)
    header = [
        dict({"name": n, "rowid": i}, **props)
        for i, (n, props) in enumerate(spec.as_dict()[name]["fields"].items())
    ]
    out.append({"filename": name, "header": header, "data": df.reader.table_data})
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=4)
with open(out_path, "rb") as f:
    digest = hashlib.sha256(f.read()).hexdigest()
print("wall %.2fs rows %d sha256 %s" % (
    time.perf_counter() - t0, sum(len(x["data"]) for x in out), digest))
print("peak_rss_kb", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
```

Run it three times. The output hash must not change.

## Python 3.12

Every run above used Python 3.12.3. The suite fails in the same places as the
3.12 run before the changes, and no new 3.12-only failure appeared. Python 3.11
and 3.13 are not installed, so a wider range is not proven. The constraint stays
at `^3.11`.

## Changes on this branch

- the survey commit: baseline; license set to `GPL-3.0-only` and author set to
  Fábio Rodrigues Sousa.
- the export commit: DAT export uses the real `.datc64` names, missing tables
  exit 1, zero-row tables are kept, and handler tests were added.
- the data commit: repeatable CDN cache, cache test, and this documentation.
