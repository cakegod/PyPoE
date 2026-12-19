# PyPoE maintenance and parity checks

**Historical measurements.** The numbers below come from earlier commits and
local game caches that are not retained in this checkout. They record past
runs and cannot be reproduced from the bundled data here.

## Before the migration

Measured at `9f2b69fd` on Linux with Python 3.12.14 and English local caches.
The 217 package Python files contain 52,302 hand-written lines and 30,009
generated schema lines. Count all tracked Python under PyPoE, excluding only
the two generated base schemas. Count moved logic, keep tests separate and
record new dependencies. The readers account for 7,392 lines.

Use a separate checkout with the same caches for the reference run. From the
checkout set `P1` to the 3.30.0.9.2 cache and `P2` to the 1.0.0.4.3 cache.

```sh
export PYTHONPATH="$PWD"
python tools/release/poe1_hash.py --data-dir "$P1"
python tools/release/bench_wiki.py --runs 3 --data-dir "$P2" --patch 1.0.0.4.3 \
    --expect-sha256 ffa6af4997adc643dec8746c16ec6cb91efe1a4c80de3285345d1cb2b5c63b99
for root in "$P1" "$P2"; do
    PYPOE_DATA_DIR="$root" pytest -q -m slow tests/integration/test_export_parity.py
done
PYPOE_DATA_DIR="$P2" pytest -q -m slow tests/integration/test_wiki_updates.py
python -m tools.browser_benchmark "$P2" 1.0.0.4.3 --kind all --warm 4 --runs 3
```

| Measurement | Reference result |
|---|---|
| PoE 1 ordered title and text pairs | 78,220 pairs in 123,846,150 bytes, SHA-256 `8460bfbb4c27eec6b8eee7e8b6bc1a06e03d1d9f92ae10fb3c799331cefae9b6` on two runs |
| PoE 2 batch | 31,102 pages in 24,586,939 bytes, median 10.119 s CPU and 10.104 s wall, peak 621.4 MiB |
| PoE 2 gem files | 1,383 drafts including 370 for review, plus 58 internal records in the audit |
| All resources, median cold / reopened | Names 724 / 144 ms, first gem after names 1,078 / 15 ms |

The PoE 1 hash includes alternative titles. The PoE 2 batch excludes gems.
The separate file tests cover those distinctions. Normalize only operating
system line endings for the cross-platform file tests. Check a changed digest
against individual records and independent source evidence before accepting it.
Record omissions and warnings separately from the byte comparisons.

Repeat the benchmarks on the same host when investigating a change over 10%.
Measure cold discovery, warm previews and export separately. The three-run
browser check is a smoke test. Use the [browser performance procedure](browser-performance.md)
for larger samples. No credentials or wiki writes are needed.

## Changes through phase 4

The public TUI shell owns previews and saves. Its CLI reference reads the
command parser directly. Both games use the same object inheritance and
passive graph readers. File readers accept local paths, bytes and binary
buffers. Downloads go through the build commands.

- Use `FileSystem.get_file(path)` for normal reads. A local GGPK follows the
  directories on that path. An indexed file decodes only the needed chunks
  from the bundle's own byte range. Use `build_directory()` for an explicit
  walk. `GGPKFile.read()` retains physical header order for archive inspection.
- Use `table.one(column, key)` for a required unique result. With deferred
  cells, `row.raw(column)` reads the original field even after a foreign key
  has resolved. `row[column]` follows the configured relations.
- `get_translation()` returns one result. Read `.lines` for text,
  `.formatted_values` for amounts, and `.missing` for unmatched inputs.
  Each entry in `.matches` keeps its own inputs and selected branch.
  An unmatched branch has no output and cannot inherit another line's markers.

### Repairing a previously complete cache

The old full-build check skipped DAT files outside the generated schema.
That left `Data/mat_table.dat` unavailable to the Lua catalog in a 213-file
PoE 2 cache. Discovery and verification now include the same physical tables
as catalog generation. Run without a table filter to repair the full cache.
The pinned English build used 214 verified files here.

```sh
python -m pypoe build download --game 2 --patch 1.0.0.4.3 --cache-dir "$(dirname "$P2")"
python -m pypoe build verify --game 2 --patch 1.0.0.4.3 --cache-dir "$(dirname "$P2")"
```

### Size

The first four phases reduce the package to 208 Python files and 48,028
hand-written lines, down 4,274 lines (8.2%). Both generated base schemas are
unchanged. To repeat the measurement on a clean checkout, run

```sh
git ls-files 'pypoe/*.py' ':!pypoe/game/schemas/poe1.py' ':!pypoe/game/schemas/poe2.py' | xargs wc -l
```

Both game export digests matched the baseline. All 25 PoE 1 jobs retained
their counts and warnings. The three-run PoE 2 batch median was 10.465 s CPU
and 10.427 s wall, with a peak of 620.7 MiB. The repaired catalog had 1,107
ready tables and 1,019,943 rows including the two inline layouts.

## Shared exports

Phase 5 introduced `pypoe/export`. The catalog lists resources and optional
comparison scopes. A job loads its selected builder on demand. One
`DataContext` owns the build, schema, tables and translation caches during
an operation. A nested builder restores the caller's language and translation
rules even if it fails. Use a new context after changing the game, source,
language or build. `BuilderOptions` holds the selection and `Draft` carries
the rendered content and stable identity into comparison.

The intermediate package contained 48,205 hand-written lines. The two
pinned digests and all 25 PoE 1 job counts matched. The PoE 1 warning
multiset also matched after removing checkout paths and line numbers.

Phase 6 moved local exporters to the same draft type. Both games render each
record once. Alternative titles share that content. Candidate matching reads
the draft without carrying editor values over to the next candidate. Gem
checks compare rendered fields with the original inputs and independently
enumerate expected variants. The local batch streams those drafts in job
order. Use `batch export --game 1` for the PoE 1 suite.

Hand-written package size was 47,854 lines. The PoE 1 batch, including
alternative titles, reproduced the same digest as the original page gate.
The PoE 2 batch reproduced its digest too. The two base schemas and the
set of required dependencies are unchanged.

## Review after phases 7–9

`9f2b69fd` and `4cb0795b` use the same 12 required dependencies and four
optional dependencies. Counting package files as above and AST definitions (including
methods, nested functions and async functions) gives the following totals.

| Revision | Files | Hand-written lines | Classes | Functions |
|---|---:|---:|---:|---:|
| Original | 217 | 52,302 | 429 | 2,210 |
| Phase 7 | 211 | 48,202 | 362 | 2,016 |
| Phase 9 | 210 | 48,188 | 361 | 2,021 |

This saves 4,114 lines (7.9%). No package logic moved into non-Python files.
Generated schemas still occupy 30,009 lines. Outside the package the release
and benchmark tools shrank by 77 lines. Tests are counted separately.

For an ordinary resource, implement its builder and declare its capabilities
in `export/catalog.py`. The CLI parser and terminal export menu use that
definition. A new scope with an existing selection method needs one entry in
`SCOPES`. The missing implicit modifier comparison uses that entry to enforce
creation only. An unfamiliar template or a different identity rule still
needs an explicit site contract and tests.

### Offline checks

The pinned caches were unavailable for this review. The earlier full-build
results above remain the reference. Rerun those checks with both caches
when available. The following measurements use only committed inputs and
simulated wiki reads.

Linux, Python 3.12.14, one CPU, identical dependencies. Each measurement
is the median of 13 fresh processes per revision with alternating order.
Times are wall milliseconds. Memory is the median peak resident size of the
worker in MiB. Cold runs include interpreter and CLI startup. Warm previews
start after the first response. Decode and translation timings exclude
imports. Comparison includes the report and a new, empty history.

| Workload | Original ms | Phase 9 ms | Original MiB | Phase 9 MiB |
|---|---:|---:|---:|---:|
| Cold `python -m pypoe --help` | 94.94 | 102.23 | 19.23 | 19.20 |
| 500 warm Widowhail reader requests | 32.67 | 16.71 | 46.38 | 45.60 |
| Decode ItemClasses and read 105 names, 200 times | 124.14 | 122.33 | 35.84 | 34.38 |
| Load both custom description files 12 times | 61.04 | 61.84 | 36.39 | 34.82 |
| Cold compact English ItemClasses JSON | 224.30 | 213.19 | 41.98 | 41.77 |
| All bundled uniques to wikitext | 246.66 | 248.34 | 39.28 | 38.41 |
| All bundled uniques to Lua | 252.63 | 241.78 | 39.35 | 38.46 |
| Compare 800 simulated PoE 2 areas | 102.09 | 95.08 | 44.18 | 44.08 |

An initial nine-run comparison found 10.8% slower warm previews. The reader
rebuilt the name set and scanned every row for each selection. Indexing the
snapshot once cut the original preview time by 49%. Multi-name queries
retain file order and an alias cannot emit a second draft.

- Both formats produced 514 files, including two review holds. SHA-256 over
  each sorted relative filename, NUL and file bytes matched in all three
  revisions. Stderr matched after substituting the output directory.
- The separate Prism gem test produced identical checked and held files,
  audit JSON and warnings. Equipment for both games, four PoE 1 map cases,
  a sparse PoE 2 modifier and the real ItemClasses fixture matched too.
- The area comparison used 200 each of current, changed, absent and
  mismatched IDs. All revisions issued 16 simulated requests, recorded the
  same 800 coverage rows and proposed the same 400 title and text pairs.
- The offline tests also cover invalid archives and references, language and
  game separation, Liquid Emotion outcomes, Aldur rune dependencies, granted
  skills, creation-only modifiers and interrupted writes. In the Phase 8
  run including slow tests, 2,413 passed and 1,528 skipped. Of the skips,
  1,468 were slow cases requiring local game data.

## Shared table layouts and translation records

`pypoe schema generate` still produces a standalone candidate. For a bundled
update, generate both games from the same upstream JSON into a fresh directory:

```sh
python - <<'PY'
from pathlib import Path
from pypoe.game.schemas.generator.import_schema import bundled_modules

out = Path('candidate')
out.mkdir()
for name, text in bundled_modules('schema.json').items():
    (out / name).write_text(text, encoding='utf-8')
PY
ruff check --fix candidate && ruff format candidate
```

Review and install the three files together in `pypoe/game/schemas`. The shared
factory creates independent objects for each game. A group is `(type, name,
..., optional_metadata)` in disk order. Only consecutive columns with identical
metadata can be grouped. `bundled_modules()` regenerates the installed schemas offline. With a JSON
source it replaces the current layouts and derives historical differences from
the installed versions. Never hand-edit generated offsets. Verify all four
ordered schema digests and run the schema and DAT tests before installation.

Offline comparison with `4d06ac99`, Linux, Python 3.15.2. Median CPU milliseconds
of 13 runs after warmup, garbage collection before each run. Retained bytes are
`tracemalloc` current allocations after a separate load and collection, not RSS.

| Operation | Before ms | After ms | Before bytes | After bytes |
|---|---:|---:|---:|---:|
| Reload both base schemas without validation | 40.86 | 10.32 | 6,623,298 | 1,886,647 |
| Reload both custom descriptions | 6.12 | 5.46 | 699,585 | 518,470 |
| Render 1,195 cases from those descriptions | 12.40 | 10.60 | — | — |

For each description in file order, supply every ID with the same value: 0,
1, -1, 50 and `StatRange(1, 5)` in turn. The SHA-256 of the UTF-8 `repr` of the
list of `(result.lines, result.formatted_values)` pairs was unchanged:
`98788841ae340f662f19ee951feca82a330b191b0ec5f7f7c8e91802a6e1de57`.
Both base specifications and both patch variants also matched the original
`json.dumps(spec.as_dict())` byte for byte, including field order. These
measurements do not cover a full client export.

### Ordered schemas and release checks

Compared with `764fc468`, all 38,703 physical fields in the four installed
layouts retain their order, names, types and metadata. The derived views of
`Mods.dat` now include slots seven and eight. The old view exposed six even
though the client layout and the wiki exporter described eight.

| Layout | Tables | Physical fields |
|---|---:|---:|
| PoE 1 | 999 | 7,843 |
| PoE 2 legacy | 1,312 | 9,828 |
| PoE 2 initial 1.0 | 1,398 | 10,515 |
| PoE 2 current | 1,398 | 10,517 |

Of the 104 tables with different physical definitions in both the legacy
and current PoE 2 schemas, 75 only gained trailing fields, 20 grew and
changed earlier fields, six shrank and three retained their width.
`BaseItemTypes.dat` grew from 360 to 365 bytes by appending `Unknown1` and
`Flag2`. In `Characters.dat`, the string pointer at offset 484 became a
foreign key. In `BetrayalUpgrades.dat`, a list of integers became a list
of references without changing row width. These are differences between
schemas. They establish the risk of using the wrong layout for a build.

The DAT reader requires exact widths unless a low-level caller explicitly
sets `allow_trailing_columns=True`. A loose, unversioned name search can retry
the complete search with the current schema after a legacy width mismatch.
Pinned exports never retry with another generation. Integer null markers
apply only to integers. Relational readers check the key type before resolving
a link, so a boolean cannot select a row by number. Zipped columns must have
equal lengths before the first result is read. Standard and alternate gem
quality vectors are checked separately before any infobox fields are written.

Historical edits now include their expected column groups. The generator
refuses stale edits even when the new columns have the same size. This
increases the three generated files from 14,713 to 15,049 lines, while
their combined size falls from 608,873 to 601,534 bytes. Handwritten
production code grew by 494 lines to enforce the contracts.

For each new build, review the physical differences first. Create a candidate
with the upstream JSON, run the schema import tests, and compare the candidate
against a pinned client. Check relation targets and representative values
against independent game evidence. Record the bundle index hash and coverage
in the [data audit](wiki-data-audit.md). Only then add the reviewed
`Specification.layout_digest()` and those observations to `_AUDITED` in
`wiki/poe2/catalog.py`. The digest covers ordered physical fields including
references. It detects changes to the reviewed schema. It cannot prove the
original interpretation of the bytes.

| Offline measurement | 764fc468 | 9b32f2c9 |
|---|---:|---:|
| Reload both base schemas | 6.23 ms | 4.36 ms |
| Load all four layouts | 17.45 ms | 7.84 ms |
| Load all four and expand all physical fields | 63.38 ms | 57.05 ms |
| Regenerate the three modules from installed layouts | 215.78 ms | 132.00 ms |
| Retained after reloading both bases | 2.22 MB | 1.00 MB |
| Retained with all four layouts expanded | 11.92 MB | 6.03 MB |

Linux, Python 3.15.2, one CPU, fixed hash seed. Each time is the mean of
two batch medians in baseline, candidate, candidate, baseline order. After
warmup each batch timed 17 loads, nine expansions or five regenerations
using process CPU time, collecting garbage before each sample. Schema
loads used `reload=True` for the two base modules and selected the two
historical versions separately. Memory is retained Python allocation in
decimal MB from separate `tracemalloc` runs after collection. The two-base
measurement used warmed modules and the expanded measurement started
before loading the layouts. These results exclude downloading and decoding
a game client.

### Typed DAT decoding

A table schema owns the lifetime of its decoding plans, one per pointer width.
Readers share immutable offsets, native unpack formats and alias targets.
Rows, file buffers and indexes belong to individual readers. Parquet takes
its column types from the same casts, including pointer targets and padding.

Compared with `959a630d`, the ordered names, row sizes, offsets, binary formats
and Arrow types matched across 38,703 physical columns at both pointer widths.
JSON and Parquet output for the bundled 105-row PoE 1 ItemClasses fixture
matched byte for byte. All eleven benchmark result hashes matched.

Run the offline wire-format checks with
`pytest -m "slow or not slow" tests/unit/game/formats/test_dat_{layouts,properties}.py`.
The first test encodes three rows per installed layout independently of the
decoder, exercising both pointer widths and all four reader modes. That
covers 928,872 field reads including nested lists, padding and integer nulls.
Hypothesis varies list lengths, null markers and out-of-bounds counts. These
tests establish agreement with the declared types. They cannot detect an
incorrect interpretation shared by the schema and the reader.

| Workload | 959a630d CPU ms | 25ca3c2a CPU ms |
|---|---:|---:|
| Construct 1,000 Mods readers with a warm plan | 120.52 | 12.46 |
| Reopen all 1,398 current PoE 2 layouts | 12.79 | 6.65 |
| Decode ItemClasses and read all names 100 times | 60.00 | 43.31 |
| Read those names with deferred cells 100 times | 29.93 | 25.43 |
| Float lists, 2 / 64 elements | 13.63 / 52.38 | 11.95 / 22.78 |
| Signed 32-bit lists, 2 / 64 elements | 13.55 / 42.44 | 11.56 / 23.83 |
| Unsigned 16-bit lists, 2 / 64 elements | 13.20 / 39.15 | 12.77 / 16.68 |
| Decode synthetic mat_table | 323.80 | 238.63 |

Linux, CPython 3.15.2, one CPU. Each entry averages two seven-run medians
in baseline, candidate, candidate, baseline order. Each list workload
decodes 2,048 synthetic rows three times. The synthetic material table uses
the [audited record counts](wiki-data-audit.md). Imports, fixture preparation
and hashing are outside the timed sections. Small differences varied between
runs, particularly for deferred reads and short lists. The measurements
cover individual operations, excluding a full game export.

The cache trades initial work and memory for reuse. Opening every current
PoE 2 layout for the first time on a freshly reloaded schema took 35.89 ms
before and 45.12 ms after, averaging two nine-run medians. Retained Python
allocations for that scan grew from 3.45 MB to 6.65 MB, measured separately
with `tracemalloc` after garbage collection. Dropping the schema releases
the plans. A 256-entry eviction limit performed poorly on repeated full scans.

In a separate CPython 3.11.18 experiment, compiling the updated material
decoder with mypyc 2.5.0 took 184.8 ms per decode versus 179.1 ms in Python
(median of ten runs each). The package uses the standard library's native
`struct` unpacking and needs no additional build tooling.

Run from the repository root in the project environment. Each line prints
the workload, iterations, median CPU milliseconds and result SHA-256.

```sh
baseline=$(mktemp -d)
git archive 959a630d PyPoE | tar -x -C "$baseline"
for src in "$baseline" "$PWD" "$PWD" "$baseline"; do
    PYTHONHASHSEED=0 PYTHONPATH="$src" taskset -c 2 python tools/redesign/bench_dat.py
done
```

## Cross-game wiki exports

`pypoe/wiki/model.py` defines `POE1` and `POE2`. Each client's `BaseParser`
binds one adapter to the shared `WikiParser` session. Use the adapter for
native column names and the client modules for joins, visibility rules and
translations. Put selection and export loops in `pypoe/wiki`, not in a second
client implementation.

- Template builders produce `Record` objects. `key` identifies the source;
  `title` names an article. Set `file_label` only when the local name differs
  (for example, maps omit the series from the filename). Data namespaces and
  filename stems belong to `export/catalog.py`. Review issues and local-only
  reasons travel with the record, not with the translated title.
- Lua table builders project native rows before `schema.lua` writes a module.
  They share the recursive writer, not the template argument encoder: table
  numbers and booleans must retain their types. Both paths produce `Draft`s.
- Run `pytest -q tests/unit/wiki/test_domain_model.py` when adding a paired
  resource. It checks the catalog dispatch for both clients, equivalent area
  rows and the distinction between exact and bulk skill failures.
