# PyPoE maintenance and parity checks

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
python -m PyPoE build download --game 2 --patch 1.0.0.4.3 --cache-dir "$(dirname "$P2")"
python -m PyPoE build verify --game 2 --patch 1.0.0.4.3 --cache-dir "$(dirname "$P2")"
```

### Size

The first four phases reduce the package to 208 Python files and 48,028
hand-written lines, down 4,274 lines (8.2%). Both generated base schemas are
unchanged. To repeat the measurement on a clean checkout, run

```sh
git ls-files 'PyPoE/*.py' ':!PyPoE/game/schemas/poe1.py' ':!PyPoE/game/schemas/poe2.py' | xargs wc -l
```

Both game export digests matched the baseline. All 25 PoE 1 jobs retained
their counts and warnings. The three-run PoE 2 batch median was 10.465 s CPU
and 10.427 s wall, with a peak of 620.7 MiB. The repaired catalog had 1,107
ready tables and 1,019,943 rows including the two inline layouts.

## Shared exports

Phase 5 introduced `PyPoE/export`. The catalog lists resources and optional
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
