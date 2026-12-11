# PoE 2 Wiki `all` performance

> **Historical.** This snapshot has 27,495 pages and the old `fdabc609...` hash.
> Use [page-hash-baseline.md](page-hash-baseline.md) for the current 27,927-page
> baseline (`39dfd498...`).

Measured on the 0.5.5.10 cache and `/tmp/poe2wiki_titles.json`, before release day.
All runs use one process and `--wiki-dry-run`; no wiki writes were made.

## Snapshot and proof

| Item | Value |
| --- | --- |
| Cache | `.cache/pypoe2/0.5.5.10` |
| Snapshot SHA-256 | `d2850bc05d9ff7d46a465f1ea0da77fba74303cd6b8cdaf838eb44e851a40a6b` |
| Baseline wall time | **191.5 s** |
| Baseline peak RSS | **5,256.4 MB** |
| Final wall time | **116.1 s** |
| Final peak RSS | **5,172.1 MB** |
| Pages / new / update / failed | **27,495 / 520 / 26,975 / 0** (both) |
| Rendered output | 27,495 length-prefixed title/text rows, 22,235,026 bytes |
| Output SHA-256 | `fdabc609a94908413e4b812b968e379b2ffb26528ac3d4fddac0c5173ab9d7b0` (both) |

Two final runs held: 119.2 s / 5,172.2 MB and, with the sampler enabled,
116.1 s / 5,172.1 MB. Both had the same page count, byte count and hash.
The unsampled baseline was 191.5 s; the per-builder baseline run took 197.8 s
with sampling enabled.

Reproduce with:

```bash
PYTHONPATH="$PWD" \
PYPOE2_DATA_DIR="$PWD/.cache/pypoe2/0.5.5.10" \
poetry run pypoe_exporter poe2wiki all --wiki-dry-run \
  --wiki-titles /tmp/poe2wiki_titles.json
```

Per-builder timings and peaks use `PYPOE_ALL_DEBUG=1 PYPOE_ALL_MEMORY=1`.

## Checkpoint proof

Each checkpoint was a full run with the same cache, title snapshot and hash
harness. The tag-handler checkpoint was produced from a temporary worktree at
baseline plus only that change; the GC checkpoint adds only the new cleanup
cadence; the final checkpoint adds the raw-buffer release.

| Checkpoint | Pages | Hash | Wall | Peak RMS | Target moved |
| --- | ---: | --- | ---: | ---: | --- |
| Baseline | 27,495 | `fdabc609…` | 191.5 s | 5,256.4 MB | — |
| Tag handler reuse | 27,495 | `fdabc609…` | 168.5 s | 5,256.8 MB | −23.0 s time |
| Tag handler + GC cadence | 27,495 | `fdabc609…` | 120.5 s | 5,257.0 MB | −48.0 s time |
| + raw-buffer release (final) | 27,495 | `fdabc609…` | 116.1 s | 5,172.1 MB | −4.4 s, −84.9 MB |

The base `.it` cache was tested as an extra checkpoint: 174.5 s / 5,256.6 MB,
slower than the 168.5 s tag-only run. It was not kept.

## Per-builder time and peak RSS

Baseline values are from the sampled baseline run. After values are from the
sampled final run.

| Builder | Pages | Before time | Before peak | After time | After peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| items | 1,627 | 108.5 s | 5,184.2 MB | 57.9 s | 5,151.6 MB |
| mods | 16,911 | 26.5 s | 4,988.9 MB | 13.9 s | 4,902.8 MB |
| passive | 8,424 | 36.2 s | 5,022.5 MB | 20.3 s | 4,949.0 MB |
| alternate passive | 76 | 1.3 s | 5,022.1 MB | 1.3 s | 4,946.0 MB |
| area | 421 | 4.1 s | 5,037.4 MB | 2.6 s | 4,961.2 MB |
| incursion rooms | 0 | 1.3 s | 5,037.4 MB | 1.3 s | 4,953.9 MB |
| lua ot | 2 | 2.6 s | 5,030.3 MB | 2.5 s | 4,953.9 MB |
| lua minimap | 2 | 2.6 s | 5,030.3 MB | 2.5 s | 4,953.9 MB |
| lua monster | 4 | 2.7 s | 5,041.5 MB | 2.6 s | 4,965.3 MB |
| lua packs | 1 | 2.7 s | 5,036.5 MB | 2.5 s | 4,960.2 MB |
| lua keywords | 2 | 2.7 s | 5,041.5 MB | 2.5 s | 4,966.6 MB |
| lua tags | 1 | 2.6 s | 5,041.5 MB | 2.5 s | 4,964.4 MB |
| lua gemtags | 1 | 2.6 s | 5,041.5 MB | 2.6 s | 4,964.4 MB |
| ascendancy | 23 | 1.3 s | 5,041.5 MB | 1.3 s | 4,964.4 MB |
| **total** | **27,495** | **197.8 s** | **5,256.5 MB** | **116.1 s** | **5,172.1 MB** |

The item builder sets the peak. It starts at 4,358.0 MB after parser setup
(4,442.6 MB before the raw-buffer change) and reaches 5,151.6 MB while it
renders. The later builders reuse that context and do not exceed the item peak.

## Profile: top 10 functions by own time

Baseline `cProfile` run: 249.3 s wall (profiler overhead), 27,495 pages, same
output hash. Total profiled time 249.41 s.

| Own time | Calls | Function |
| ---: | ---: | --- |
| 151.419 s | 119 | `gc.collect` |
| 13.128 s | 3,223 | `DatReader.build_index` (`dat.py:695`) |
| 8.049 s | 17,205,249 | `DatReader.__getitem__` (`dat.py:395`) |
| 5.953 s | 12,813,257 | `DatRecord.__init__` (`dat.py:492`) |
| 5.948 s | 8,744,270 | `DatReader._cast_from_spec` (`dat.py:812`) |
| 4.792 s | 2 | `Bundle._read` (`bundle.py:602`) |
| 4.462 s | 16 | `TranslationFile._read` (`translations.py:1647`) |
| 4.064 s | 50,079,675 | built-in `isinstance` |
| 4.047 s | 34,601,632 | `array.array.append` |
| 4.009 s | 14,744,623 | `Translation.__eq__` (`translations.py:247`) |

`gc.collect` was 61% of profiled time. The 119 calls were four-chunk cleanups
plus one cleanup per builder. `TagHandler.__init__` rebuilt the
`BaseItemTypes.Name` and `Words.Text` indexes 2,724 times; those builds account
for most of the `build_index` calls.

Cold start is dominated by translation parsing: `TranslationFile._read` has
4.462 s own time and 17.450 s cumulative time, and `Bundle._read` has 4.792 s
own and 12.838 s cumulative. `DatReader.get_file` is 19.667 s cumulative.
`specification.load` is import-cached; no second specification build was
observed. The baseline `ItemsParser.__init__` cumulative time is 38.826 s;
`FileSystem.__init__` is 12.838 s and `RelationalReader.__init__` is 14.362 s.
Those setup times were not separately re-measured after the changes; the
memory change at item setup was 84.6 MB.

## Memory holders and sharing

All builders share one `FileSystem`, one `RelationalReader`, one
`TranslationFileCache`, one `OTFileCache`, one `ITFileCache` and one custom
translation file. `BaseParser` stores them in `_SHARED_CONTEXTS` under the data
root and language; `all.py` sets `shared_context=True` for every builder.
`specification = load(...)` runs before the shared-context lookup, but the
specification loader is import-cached, so this does not create a second table
index.

Approximate peak RSS during setup, measured by reading `ru_maxrss` after each
step:

| Stage | Peak RSS |
| --- | ---: |
| imports | 70.9 MB |
| specification | 78.5 MB |
| file-system index | 460.6 MB |
| `RelationalReader` (51 tables, indexes and relations) | 2,731.9 MB |
| translation cache plus first `.csd` | 2,992.7 MB |
| all four item `.csd` files | 3,019.0 MB |
| item parser ready (90 tables, before raw-buffer change) | 4,442.6 MB |
| item parser ready (after raw-buffer change) | 4,358.0 MB |

The shared reader, not per-builder copies, holds most memory. The item parser
adds the remaining tables and indexes that it needs while it processes rows.

## Top allocators

A full-run `tracemalloc` trace was killed by the VM at about 6 GB. It was not
used for the claims below, and no full-run allocation percentage is claimed.
Two bounded snapshots were taken instead.

Translation parsing, one 10,759-translation file:

- traced current 234.0 MiB, traced peak 292.0 MiB;
- top line: `bundle.py:223`, 29.6 MiB in 1 allocation;
- `translations.py:1725`, 21.1 MiB in 345,079 allocations;
- `translations.py:583`, 14.5 MiB in 240,996 allocations;
- `translations.py:1696`, 14.5 MiB in 276,173 allocations;
- `translations.py:553`, 13.1 MiB in 343,512 allocations;
- four `translations.py:991/992` lines, 11.8 MiB each.

Item processing after parser setup:

- traced current 483.0 MiB, traced peak 826.1 MiB; process RSS 5,347.7 MB;
- top line: `bundle.py:223`, 464 MiB in 8 allocations;
- all remaining traced lines are below 5 MiB (`dat.py` row casts and records).

The 464 MiB is the decompressed bundle payload retained by the file system.
`DatReader` also kept a second reference to each table's raw bytes; that second
reference is now released after parsing. This is the measured memory saving in
the final result.

## Changes kept

1. **Reuse the tag handler and its indexes** (`parser.py`).
   `TagHandler` now checks for an existing index before building it, and one
   handler is cached on the reader. This removes the 2,724 repeated index builds.
2. **Collect the full heap only every eight chunks** (`all.py`).
   Four-chunk cleanups now use a young-generation collection. Every eighth
   cleanup and every builder boundary still does a full collection plus
   `malloc_trim(0)`. This removes most of the 151 s spent in `gc.collect` while
   holding peak RSS near the baseline.
3. **Drop `DatReader._file_raw` after parsing** (`dat.py`).
   The raw bytes are only needed while rows are cast. Releasing the second
   reference saves 84.9 MB at the final peak.

Focused tests cover tag-handler reuse and the raw-buffer release. The full
data-backed suite passed: 1,879 passed, 463 skipped, 26 xfailed in 38.80 s.

## Experiments rejected

| Experiment | Result | Decision |
| --- | --- | --- |
| Base `.it` cache | 174.5 s, 5,256.6 MB, same hash | Rejected: slower than 168.5 s tag-only |
| Young-generation cleanup only | 70.5 s, 5,497.3 MB, same hash | Rejected: +240.9 MB peak for the extra speed |
| Lazy indexes (`auto_build_index=False` for `all`) | 127.4 s, 5,467.4 MB, only 26,355 pages, different hash | Rejected: output loss and higher peak |
| Trim after each item translation file | 133.6 s, 5,256.1 MB, same hash | Rejected: 10 s slower, no memory gain |

The speed-for-memory trade that was kept is the eight-chunk cadence: it keeps
the baseline peak while removing most of the GC time. The raw-buffer release is
a pure memory win.

## What I would do next for memory

The 464 MiB decompressed bundle payload and the ~2.7 GB `RelationalReader`
index/record graph are the remaining large holders. The next step is to make
the reader's indexes lazy without changing page selection: the first lazy
attempt dropped 1,140 pages, so it was not kept. A safe version needs a
missing-index hook that builds the index on first access, then a full hash and
page-count check. The alternative is to evict bundle payloads only after all
on-demand tables for a builder have been read; that needs a measured reload
cost before it can be accepted.
