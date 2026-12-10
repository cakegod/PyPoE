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

## Suite triage (2026-12-10)

The first run stopped in collection. After the repairs below, `pytest -q` reports
**395 passed, 3 failed, 1,548 skipped, 0 errors**. The 3 failures are the wiki
links left for Fábio.

No failure came from a moved game table, column or id. The dat and translation
tests use local fixtures; the patchserver tests need a live server.

| File | Test(s) | Error | Verdict | Evidence |
|---|---|---|---|---|
| `test_wiki_item_parser.py` | `TestBaseParser` collection | `AttributeError: _SKILL_ID_TO_PROJECTILE_MAP` | stale test | `ItemsParser` has no projectile map. The mapping no longer exists, so the auto-add line was removed. |
| `test_parser.py` | `test_interwiki_linker` (3) | expected `[[Level|level]]`, `[[Stun Support|level 6 Stun]]`, `[[Faster Casting Support|level 10 Faster Casting]]` | stale test, needs Fábio | `_inter_wiki_map` has a `Stun` link but no `Level` or `Faster Casting` entry. The desired wiki text is not documented. |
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

## Confirmed defects, in order of value

1. **DAT export is silently broken on current bundles.** Exit 0, `[]` output.
   Extension mismatch. A typo also exits 0.
2. **No usable data path without a local install.** The documented CDN host is
   dead; the patch server port is blocked; `FileSystem` cannot read HTTP. A
   fetcher is needed. The reader itself works.
3. **The bundle index has a 6.9 s / 1.4 GB fixed cost.** All 3M file records are
   built before the first table is read.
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

### 3. Make the bundle index lazy

Type: speed and memory.  
Evidence: 6.90 s and 1.43 GB before the first table; 83% of wall time.  
Risk: medium. `FileSystem` and `RelationalReader` rely on `index.files`,
`index.directories` and `get_file_record()`. Keep those interfaces. Build
records only for the requested path, or store a compact path map.  
Proof: same slice under 2 s and under 300 MB, with the baseline SHA-256
unchanged.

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
