# Goose vs upstream PyPoE — 2026-12-23

Across eight single-table DAT exports to pretty JSON, Goose was **30–126× faster** and used **79–88% less peak RSS** on this machine. The slowest of the eight exports, PoE 1 Mods, took **7.69 s upstream vs 255 ms in Goose**. This is a comparison of complete tasks, not a language benchmark or an estimate for the whole application.

The comparison covers 23 pairs of workloads (210 measured processes plus warm-ups), with additional resident loops. Times and peak RSS are medians. Ratios are upstream divided by Goose.

## Stock CLI: JSON from loose tables

| Game / task | Pairs | Upstream ms | Goose ms | Time ratio | Upstream MiB | Goose MiB | RSS ratio |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 / ItemClasses | 5 | 652.28 | 5.77 | 113.0× | 86.9 | 10.7 | 8.2× |
| 1 / BaseItemTypes | 5 | 1,122.97 | 23.01 | 48.8× | 98.3 | 14.7 | 6.7× |
| 1 / Stats | 5 | 1,452.84 | 39.01 | 37.2× | 105.1 | 16.2 | 6.5× |
| 1 / Mods | 3 | 7,691.64 | 254.76 | 30.2× | 223.9 | 45.6 | 4.9× |
| 1 / Batch | 5 | 1,956.57 | 56.74 | 34.5× | 117.0 | 16.8 | 7.0× |
| 2 / ItemClasses | 5 | 763.96 | 6.05 | 126.2× | 90.3 | 10.6 | 8.5× |
| 2 / BaseItemTypes | 5 | 1,133.49 | 24.35 | 46.5× | 101.1 | 14.6 | 6.9× |
| 2 / Stats † | 5 | 1,749.40 | 48.70 | 35.9× | 114.0 | 16.8 | 6.8× |
| 2 / Mods † | 3 | 3,794.59 | 119.75 | 31.7× | 150.6 | 26.7 | 5.6× |
| 2 / Batch † | 5 | 2,184.64 | 67.88 | 32.2× | 125.1 | 17.3 | 7.2× |

† Every data cell matched. Six of eight single-table files also matched byte for byte including their headers after removing one trailing LF from Goose. Two PoE 2 columns differ in **name**, not type, ordinal or serialized values. The discrepancy also affects the PoE 2 batch:

| Table | Zero-based column | Upstream | Goose |
|---|---:|---|---|
| Stats | 13 | `CannotGrantToMinion` | `Flag0` |
| Mods | 78 | `IsUnscalable` | `IsEssenceOnlyModifier` |

Consumers that address those fields by name cannot freely switch exporters. Check the source schema and patch history before renaming: identical values do not prove the intended meaning. Neither implementation was changed to match the other.

**Batch** exports BaseItemTypes, ItemClasses and Stats together. Compare with the sum of the three individual medians (a launch-cost estimate, not a separately timed shell script):

- PoE 1: upstream 3,228.1 → 1,956.6 ms (39% saved), Goose 67.8 → 56.7 ms (16% saved).
- PoE 2: upstream 3,646.8 → 2,184.6 ms (40% saved), Goose 79.1 → 67.9 ms (14% saved).

`--help` (seven launches) took 576.55 vs 3.49 ms and 74.8 vs 7.5 MiB. Different help and imports make this a startup indicator only. Do not subtract these times from unrelated commands. At the other extreme, the 81,025,080-byte PoE 1 Mods output ran at about 10 vs 303 MiB/s including startup, decoding and writing.

## Library workloads: fresh processes

### Five files directly from Bundles2

| Game / task | Pairs | Upstream ms | Goose ms | Time ratio | Upstream MiB | Goose MiB | RSS ratio |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 / 5 files | 3 | 9,371.03 | 109.90 | 85.3× | 1,413.6 | 47.6 | 29.7× |
| 2 / 5 files | 3 | 14,694.26 | 118.04 | 124.5× | 2,132.3 | 27.5 | 77.6× |

These measurements include opening the real index and extracting all five files, not a benchmark of decompression alone. Upstream `Index._read` builds dictionaries for all files and directories and expands paths. Goose `storage::index_data` keeps requested entries, scans backwards in bounded windows and stops when the primary requests are found. That difference particularly favors small known file sets. It says little about a full archive walk or subsequent requests against a retained Python index.

### One-column projection and index construction

| Game / task | Pairs | Upstream ms | Goose ms | Time ratio | Upstream MiB | Goose MiB | RSS ratio |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 / ItemClasses | 5 | 149.73 | 2.10 | 71.2× | 36.7 | 4.9 | 7.4× |
| 1 / BaseItemTypes | 5 | 472.68 | 5.15 | 91.8× | 49.0 | 9.3 | 5.3× |
| 1 / Stats | 5 | 685.34 | 8.27 | 82.9× | 60.1 | 11.9 | 5.1× |
| 1 / Mods | 3 | 4,918.20 | 20.45 | 240.4× | 181.8 | 40.3 | 4.5× |
| 2 / ItemClasses | 5 | 166.14 | 2.21 | 75.2× | 39.1 | 4.9 | 8.0× |
| 2 / BaseItemTypes | 5 | 476.12 | 5.44 | 87.6× | 50.8 | 9.3 | 5.5× |
| 2 / Stats | 5 | 923.91 | 10.67 | 86.6× | 68.5 | 12.2 | 5.6× |
| 2 / Mods | 3 | 2,156.38 | 10.86 | 198.6× | 102.6 | 21.5 | 4.8× |
| 1 / Stats + index | 5 | 741.01 | 16.61 | 44.6× | 61.0 | 13.8 | 4.4× |
| 2 / Stats + index | 5 | 951.08 | 20.20 | 47.1× | 69.1 | 14.0 | 4.9× |

The wide Mods tables show the biggest projection gap. Upstream decodes all fields even though this job only needs IDs. Goose reads the raw table into memory but decodes a selected field on demand. Index construction and reverse lookups narrow the gap: Goose must decode keys again while upstream already holds strings.

## Resident Stats: no startup, file I/O or index construction

| Game / pass | Keys | Upstream ms | Goose ms | Upstream / Goose |
|---|---:|---:|---:|---:|
| 1 / ID byte lengths | 23,661 | 9.919 | 3.286 | 3.02× |
| 1 / indexed lookups | 23,661 | 11.093 | 1.514 | 7.33× |
| 2 / ID byte lengths | 30,151 | 12.537 | 4.283 | 2.93× |
| 2 / indexed lookups | 30,151 | 14.664 | 1.834 | 8.00× |

The repeated-scan advantage is **2.9–3.0×**, not the 83–87× seen when starting a process and projecting Stats. A lookup pass is **7.3–8.0×** faster, compared with 45–47× for loading, indexing and emitting every result. In an interactive application, measure retained data separately: the fresh-process numbers greatly overstate the benefit on an already-open table. The two sets of ratios are not additive. The scan includes UTF-8 conversion, and the lookup pass uses already prepared keys rather than converting IDs again.

## Implications and limits

- **Prioritize correctness of the two PoE 2 field names.** Document or reconcile their meanings before treating the JSON interfaces as fully compatible. Avoid rewriting schema metadata just to make a benchmark pass.
- **Preserve selective decoding and bounded index access.** They are especially effective for a handful of tables. If an interactive workload repeatedly scans the same IDs, profile reuse of an existing index before considering another retained text cache. The resident tests do not justify caching all columns.
- **Measure full workflows separately.** These results do not cover wiki draft parity, API calls, TUI latency, downloads, cold disks, a full catalog export or indexing every path. Do not average the rows into a project-wide speedup. Timing the same finished output is stronger evidence than projecting one column when the two readers perform different amounts of work.
- **Noise:** system-wide swap counters moved during the run, including up to 3,710 pages written during one PoE 2 upstream bundle trial. The highest system-wide swap-in count was 30,957 pages during one PoE 2 upstream batch run (2.188 s versus a 2.185 s median). These are not per-process page-fault counts. The three upstream times were 14.66–14.93 s; Goose was 117–120 ms. The timings are useful for orders of magnitude, not fine-grained regressions.

## What was measured

- **Goose:** this checkout at `e8f96fd3b0537a7553ed196fcafb6740942fad9b`, Goose v2026.6 (runtime `7dae532b125a`), native offline build. **Upstream:** [Project-Path-of-Exile-Wiki/PyPoE at `513b08e`](https://github.com/Project-Path-of-Exile-Wiki/PyPoE/tree/513b08e1ec41b57521870f16ce49ae9d6cede198), unmodified, installed in an isolated CPython 3.11.18 environment (`pyooz` 0.0.8). Not the Python implementation in this checkout.
- **Host:** Linux 7.4.0-2-cachyos, i5-4430, four logical CPUs, 7.7 GiB RAM, HDD, `schedutil`. Shared desktop, no CPU pinning. Warm Linux page cache, not cold-disk latency. No network, downloads or build time in the measurements.
- **Inputs:** local English bundle caches for PoE 1 `3.30.0.9.2` and PoE 2 `1.0.0.5.3`. Extracted once using upstream `FileSystem.get_file`. The JSON and ID tests use those exact loose bytes, not a second index scan. The upstream DAT CLI expects `Data/NAME.dat64` even for PoE 2, so those names symlink to the same `.datc64` files. Goose sees `Data/` or `Data/Balance/` with an explicit game and patch. Upstream selects `GENERATED` (8) or `POE2` (16). No schema edits.
- **Protocol:** one uncounted warm-up per side per case, then alternating order (Goose first for even trials), one measured process at a time. `goose/bench/measure.c` times fork through process exit with `CLOCK_MONOTONIC` and takes peak RSS from `wait4`. Includes imports, loading, serialization, buffered file output and teardown, not `fsync`. Both sides write to regular files on the same filesystem. Tables give median elapsed ms and median of per-process peak RSS in MiB. Ratios divide the two medians, not averages of per-trial ratios. Three runs for expensive cases are indicative, not a tail-latency estimate.
- **Correctness:** checked file sizes every run and compared warm-up and final output hashes for each side. Compared the final files byte for byte outside the timer, checking the two reported header substitutions separately. JSON includes headers and every physical cell; allow only one final LF from Goose. ID projection emits UTF-8 `Id` values in row order, each followed by NUL. The index case builds a unique `Id` index, looks up every key in reverse row order and emits one row number per line. Bundle extraction concatenates the five files in request order. Help texts are different and serve only as an indication of startup cost.

## Reproduction notes

From the tested checkout, use the normal `tools/goose` bootstrap and `tools/goose build goose/main.goose --offline -o .cache/goose/compare/pypoe`. Compile the existing timer with `cc -O2 goose/bench/measure.c -o .cache/goose/compare/measure`. Install the pinned upstream checkout into its own venv; do not run the local `pypoe` module. Use an isolated `HOME` and run Python outside the repository import path (`python -I` for adapters). Upstream's `~/.PyPoE/exporter.conf` has a `[Config]` section with `language = English`, `version = 8` or `16`, and `ggpk_path` set to the absolute loose-file directory with the `.dat64` symlinks. The Goose loose directory contains the original client-relative names. Use absolute executable paths with the timer.

```sh
# Example: three tables from PoE 2, same order on both sides.
"$timer" "$venv/bin/pypoe_exporter" dat json "$out/upstream.json" \
    --files BaseItemTypes ItemClasses Stats >/dev/null
"$timer" "$goose_cli" --offline table export BaseItemTypes ItemClasses Stats \
    --game 2 --patch 1.0.0.5.3 --data-dir "$loose" >"$out/goose.json"
# Compare file lengths and bytes, not just row counts.
python -c 'from pathlib import Path; import sys; a,b=map(Path,sys.argv[1:]); assert a.read_bytes()+b"\n" == b.read_bytes()' \
    "$out/upstream.json" "$out/goose.json"
```

Library adapters use these public operations, not CLI timings with startup subtracted:

1. **Project**: upstream `specification.load(version=...)`, `dat.DatFile(name + ".dat", spec).read(path, use_dat_value=False, x64=True)`, then `r["Id"].encode()` for every row. Goose reads the file, calls `game::schema`, `game::open_dat(..., 8)`, resolves `column("Id")` once and calls `table.text` per row. Both buffer the complete NUL-delimited output and write it once. Upstream materializes whole records; Goose only converts the requested field. This is a task-level comparison, not a pure decoder benchmark.
2. **Index**: same load, then `build_index("Id")` versus `game::RowIndex.build`. Read each key from the table in reverse order and emit the first row ID (`index["Id"][key][0].rowid` versus `lookup(key)`). The chosen IDs are unique. Upstream also supports non-unique result lists; the Goose fast path rejects duplicates.
3. **Bundle**: `FileSystem(root)` plus `get_file(path)` versus `storage::index_data(root, paths, index)` plus `storage::load` for each path. Write each raw file to stdout, redirected to disk. Paths use `Data/` for PoE 1 and `Data/Balance/` for PoE 2, `.datc64` extension. Order: ItemClasses, BaseItemTypes, Stats, Mods, Tags. No parsing or JSON in this test. Never add the standalone medians to claim an end-to-end bundled CLI time.
4. **Resident**: after loading Stats, building the index and preparing a reversed key vector, run ten passes in one process, discard the first and time the two loops separately with monotonic nanosecond clocks. Sum the UTF-8 byte lengths of all IDs, then sum the row numbers found by key. The keys are reused, so Python can reuse cached string hashes. No printing or query creation inside the timed loops. This measures a different access pattern from a fresh process; checksums supplement, not replace, the full output checks above.

## Input fingerprints

| Game | Table | Rows | Bytes | SHA-256 prefix |
|---|---|---:|---:|---|
| 1 | BaseItemTypes | 5,670 | 2,990,610 | `27145fd67fa256cf` |
| 1 | ItemClasses | 105 | 22,081 | `aa63d34e43ed7dbf` |
| 1 | Mods | 41,345 | 35,292,752 | `40cb577ee65c1fdc` |
| 1 | Stats | 23,661 | 4,591,983 | `6478c6e2f0d2717f` |
| 1 | Tags | 1,444 | 99,658 | `51ac771e4038eb83` |
| 2 | BaseItemTypes | 5,921 | 3,077,473 | `337b191557a8be6e` |
| 2 | ItemClasses | 124 | 24,732 | `87cd719f63272ac0` |
| 2 | Mods | 18,698 | 15,463,288 | `f46a2eeaa13b4d2f` |
| 2 | Stats | 30,151 | 5,861,776 | `2b4fa19b6a51eb1f` |
| 2 | Tags | 1,364 | 110,046 | `b3a457d99b81f9a1` |

## Measured trials

Times in ms, excluding warm-up; each column is in trial order. `1` and `2` denote the game. Bundle labels refer to the first of five files.

| Task | Upstream | Goose |
|---|---|---|
| help1-cli | 585.71, 576.43, 578.53, 571.16, 579.03, 576.55, 574.77 | 3.83, 3.38, 3.19, 3.63, 3.49, 3.56, 3.27 |
| project1-ItemClasses | 148.81, 149.73, 150.48, 149.51, 151.66 | 2.19, 2.08, 1.96, 2.26, 2.10 |
| project1-BaseItemTypes | 472.68, 480.37, 474.23, 464.82, 462.24 | 5.33, 5.31, 5.05, 5.15, 4.99 |
| project1-Stats | 699.96, 690.05, 671.36, 681.41, 685.34 | 8.09, 8.27, 8.62, 8.78, 8.27 |
| project1-Mods | 4922.52, 4793.10, 4918.20 | 21.03, 19.99, 20.45 |
| project2-ItemClasses | 163.81, 167.01, 164.92, 168.60, 166.14 | 2.09, 2.47, 2.21, 2.40, 2.08 |
| project2-BaseItemTypes | 476.12, 474.67, 473.21, 497.26, 495.88 | 5.44, 5.41, 5.23, 6.18, 5.74 |
| project2-Stats | 928.73, 923.91, 970.54, 921.80, 874.58 | 11.90, 10.72, 10.67, 10.29, 10.51 |
| project2-Mods | 2155.32, 2156.38, 2158.94 | 10.86, 11.86, 10.38 |
| index1-Stats | 740.96, 741.60, 733.80, 741.62, 741.01 | 16.61, 16.42, 15.82, 17.96, 17.71 |
| index2-Stats | 936.39, 951.08, 958.71, 959.74, 946.62 | 19.94, 20.86, 20.63, 20.20, 19.62 |
| json1-ItemClasses | 648.26, 648.29, 654.78, 652.28, 659.66 | 5.77, 5.94, 5.83, 5.61, 5.23 |
| json1-BaseItemTypes | 1148.13, 1122.44, 1172.55, 1122.97, 1121.84 | 22.76, 22.85, 23.72, 23.43, 23.01 |
| json1-Stats | 1450.23, 1485.11, 1446.74, 1481.44, 1452.84 | 39.01, 40.55, 38.78, 38.69, 39.46 |
| json1-Mods | 7691.64, 7700.45, 7671.80 | 254.76, 254.51, 328.68 |
| json2-ItemClasses | 707.28, 701.12, 763.96, 773.45, 859.35 | 6.16, 5.91, 6.05, 6.39, 5.78 |
| json2-BaseItemTypes | 1227.87, 1136.41, 1121.77, 1124.69, 1133.49 | 26.45, 25.15, 24.35, 24.31, 24.35 |
| json2-Stats | 1734.57, 1752.68, 1749.40, 1736.68, 1749.43 | 48.59, 48.55, 49.02, 49.71, 48.70 |
| json2-Mods | 3802.69, 3794.59, 3786.12 | 119.75, 118.94, 122.41 |
| bundle1-ItemClasses | 9598.36, 9371.03, 9253.26 | 113.05, 109.90, 109.54 |
| bundle2-ItemClasses | 14934.97, 14694.26, 14659.81 | 119.59, 118.04, 117.11 |
| json1-Batch | 2015.04, 1973.42, 1956.57, 1930.76, 1919.81 | 55.60, 56.85, 56.88, 56.49, 56.74 |
| json2-Batch | 2173.91, 2184.64, 2198.41, 2177.80, 2187.93 | 67.88, 65.92, 66.30, 69.27, 70.61 |

## First optimization pass vs the Goose baseline

These numbers compare **two native builds**, not Goose against Python. The baseline is the original `e8f96fd3` executable above. The candidate reads four ASCII UTF-16 units at a time, precomputes the JSON column prefixes and decodes each integer once. It still validates terminators, surrogate pairs and null markers.

Each real export was first checked byte for byte against the prior build in five alternating pairs writing regular files. Separate timings below use seven alternating pairs on CPU 2 after one warm-up, with stdout redirected to `/dev/null` to limit HDD contention. The CLI still stages the whole JSON transaction on disk before emitting it. Do not compare these numbers directly to the upstream timings above.

| Game | Table / mode | Baseline ms | Candidate ms | Time saved | Baseline peak MiB | Candidate peak MiB |
|---|---|---:|---:|---:|---:|---:|
| 1 | Mods / pretty | 254.39 | 221.67 | 12.9% | 44.4 | 44.9 |
| 1 | Mods / compact | 192.97 | 165.96 | 14.0% | 44.2 | 44.8 |
| 1 | Mods / objects | 304.11 | 271.97 | 10.6% | 44.6 | 44.9 |
| 1 | Stats / pretty | 39.44 | 37.42 | 5.1% | 15.9 | 16.5 |
| 1 | BaseItemTypes / compact objects + metadata¹ | 32.29 | 30.89 | 4.3% | 14.3 | 14.5 |
| 2 | Mods / pretty | 109.66 | 99.58 | 9.2% | 26.7 | 26.6 |
| 2 | Mods / compact | 85.62 | 75.67 | 11.6% | 26.5 | 26.3 |
| 2 | Mods / objects | 129.13 | 120.05 | 7.0% | 26.7 | 26.5 |
| 2 | Stats / pretty | 45.64 | 44.12 | 3.3% | 16.5 | 16.3 |
| 2 | BaseItemTypes / compact objects + metadata¹ | 32.40 | 31.32 | 3.3% | 15.1 | 14.5 |

¹ `--compact --objects --ascii --record-length --virtual-fields`. All figures are medians. Small RSS differences are not evidence of memory savings.

- PoE 1 resident Stats ID traversal: 3.278 → 2.701 ms (17.6% less time), peak RSS 12.66 → 12.66 MiB.
- PoE 2 resident Stats ID traversal: 4.512 → 3.554 ms (21.2% less time), peak RSS 13.29 → 13.29 MiB.

Resident figures are medians of nine alternating process pairs, each reporting the median of nine warm scans. Projected IDs for the eight tables and both reverse index outputs matched in full. Malformed DAT cases (truncated header, invalid offset, unterminated text, isolated low surrogate and unpaired high surrogate) retained the same exit status, diagnostic and empty stdout.

## Paged loose DAT input vs `753e1f6c`

Same native timing protocol as the first pass: one warm-up, seven alternating pairs on CPU 2, median elapsed time and peak RSS, staged JSON to `/dev/null`. Separate regular-file comparisons matched byte for byte in all ten cases. These are **not** fresh upstream Python measurements.

| Game | Table / mode | Previous ms | Paged ms | Time saved | Previous peak MiB | Paged peak MiB |
|---|---|---:|---:|---:|---:|---:|
| 1 | Mods / pretty | 221.88 | 171.26 | 22.8% | 43.6 | 12.1 |
| 1 | Mods / compact | 167.42 | 114.76 | 31.5% | 43.7 | 12.2 |
| 1 | Mods / objects | 274.85 | 222.31 | 19.1% | 43.6 | 11.9 |
| 1 | Stats / pretty | 35.21 | 30.14 | 14.4% | 15.3 | 11.9 |
| 1 | BaseItemTypes / compact objects + metadata¹ | 30.88 | 29.46 | 4.6% | 13.5 | 11.3 |
| 2 | Mods / pretty | 101.15 | 76.75 | 24.1% | 25.6 | 11.9 |
| 2 | Mods / compact | 76.62 | 52.44 | 31.6% | 25.6 | 12.2 |
| 2 | Mods / objects | 120.70 | 95.75 | 20.7% | 25.6 | 12.0 |
| 2 | Stats / pretty | 44.82 | 36.94 | 17.6% | 15.4 | 11.6 |
| 2 | BaseItemTypes / compact objects + metadata¹ | 32.37 | 31.15 | 3.8% | 13.6 | 11.8 |

¹ `--compact --objects --ascii --record-length --virtual-fields`.

For PoE 1 Mods, a trace of scalar text references predicted 89,903 refills with one forward 256 KiB window versus 3,982 with 64 directly mapped 4 KiB pages. The exporter now uses a sequential 256 KiB row window and independent page caches for lists and strings. Cross-page values can grow reusable buffers; 768 KiB is not a hard memory cap. The optimization applies to loose JSON inputs of at least 2 MiB without an archive, index hit or integer-pointer column. Parquet and bundled inputs are unchanged.

Native `test_windowed_json` and `test_windowed_payload` cover 32/64-bit references, tiny pages, oversized values and malformed inputs. Five CLI corruptions at or above the threshold (bad magic, invalid offset, unterminated string, lone low and unpaired high surrogate) matched the previous exit status, stderr and empty stdout. These new regressions do not replace Python cases; the migration inventory is unchanged.

## Startup and staged stdout vs `ebc497f2`

Linux `/proc/PID/smaps` on PoE 1 Mods showed about 1.5 MiB anonymous RSS, but 1,032 KiB in libcrypto alone, plus zlib, zstd and the Brotli encoder pulled in by that library. JSON does not hash anything. Deferring system OpenSSL until the first digest request removes these mappings. A loader-only comparison cut median ItemClasses time from 5.82 to 4.92 ms (PoE 1) and 5.88 to 5.08 ms (PoE 2); larger table timings varied, including a 7.7% slowdown on PoE 2 Mods in that run.

The second change keeps transactional staging but publishes validated output with Linux `sendfile`, falling back to buffered copying at the first unsent byte for unsupported destinations. Compared with the loader alone, PoE 1 Stats through a pipe took 35.19 → 29.76 ms; redirected to a regular file it took 33.09 → 34.18 ms. Mods took 289.23 → 174.96 ms through a pipe and 188.91 → 183.97 ms redirected (five alternating pairs after warm-up, exporter on CPU 2, `cat` on CPU 3 draining the pipe). File timings are storage-sensitive; do not assume a universal speedup.

Combined changes, same seven-pair `/dev/null` protocol as above. Resident executable pages varied by up to ~2 MiB between runs; compare within this run, not against absolute memory readings from earlier passes.

| Game | Table / mode | Paged ms | Combined ms | Time saved | Paged peak KiB | Combined peak KiB |
|---|---|---:|---:|---:|---:|---:|
| 1 | Mods / pretty | 174.68 | 165.58 | 5.2% | 10784 | 9116 |
| 1 | Mods / compact | 119.68 | 117.05 | 2.2% | 10712 | 9012 |
| 1 | Mods / objects | 218.52 | 189.26 | 13.4% | 10748 | 9048 |
| 1 | Stats / pretty | 29.64 | 27.47 | 7.3% | 10640 | 8700 |
| 1 | BaseItemTypes / compact objects + metadata | 28.90 | 27.92 | 3.4% | 10656 | 9016 |
| 2 | Mods / pretty | 75.46 | 72.03 | 4.5% | 10848 | 9024 |
| 2 | Mods / compact | 52.35 | 50.64 | 3.3% | 10856 | 9092 |
| 2 | Mods / objects | 95.96 | 88.29 | 8.0% | 10912 | 9040 |
| 2 | Stats / pretty | 36.25 | 33.63 | 7.2% | 10588 | 8908 |
| 2 | BaseItemTypes / compact objects + metadata | 33.14 | 30.55 | 7.8% | 10772 | 9120 |

All ten regular-file outputs matched byte for byte. Pipe, append, `/dev/full`, simulated partial transfer and the five corrupt inputs from the previous pass preserved output/error behavior. `test_digest_adapter` checks file and memory digests, including multiple blocks, empty input, wrong size and a short destination. It adds no Python migration cases.
