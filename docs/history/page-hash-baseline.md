# PoE 2 wiki page hash baseline

This is the checkable output baseline for the live PoE 2 build. Use it to tell
whether a run changed rendered output or only changed speed.

The patch CDN keeps only the build the game is on right now. A baseline is
reproducible only while its patch is live. Save the cache when you measure it.

The gate pair is the newest live build of each game from
`https://data.exiledata.dev/current.json`: PoE 2 `1.0.0.2.6` and PoE 1
`3.30.0.9`. Both games have a page gate. The 1.0.0.2.5 record is kept below as
history.

| Item | Value |
| --- | --- |
| Game | PoE 2 |
| Patch | **1.0.0.2.6** |
| Cache | `.cache/pypoe2/1.0.0.2.6` |
| Cache size | 212 files, 709.5 MB |
| Command | `pypoe data download 1.0.0.2.6` |
| Pages | **30,968** |
| Failures | **0** |
| Stream bytes | **23,438,688** |
| SHA-256 | `9a76ab00e75d005f3da9387584f1834f292017dfde910539edd5e9942faa1c2e` |
| Page list | `.cache/pypoe2/1.0.0.2.6/pages.jsonl` |
| Page list SHA-256 | `fc5f2c0168c34f978dff87ad5ed15427e9b62028bdf6bb91fb5fa99bfa05c241` |
| CPU minimum | **31.973 s** |
| CPU median | **32.114 s** |
| CPU limit (+10%) | **35.170 s** |
| Wall time | 31.977 s (run 1) |
| Peak RSS | 657.2 MB (run 1) |

Reproduce the hash with:

```bash
.venv/bin/python tools/release/page_hash.py --patch 1.0.0.2.6
```

The command prints the normal builder summary and then:

```text
PAGE_HASH 9a76ab00... BYTES 23438688 PAGES 30968
```

For wall, CPU and RSS, run one benchmark:

```bash
.venv/bin/python tools/release/bench_wiki.py --runs 1 --patch 1.0.0.2.6
```

It prints a `BENCH` line and enforces the 35.170 s CPU limit.

## 1.0.0.2.6 parity

PoE 2 `1.0.0.2.6` renders the same pages as `1.0.0.2.5`. Both runs have
30,968 pages, 23,438,688 bytes, 0 failures and page hash `9a76ab00...`. The
two saved page lists are byte-identical (`cmp` returns 0), so every page title
and page hash is the same; no page changed. The 2.6 run was made from its own
cache, not from the 2.5 cache. Both cache directories stay.

| 1.0.0.2.5 history | Value |
| --- | --- |
| Cache | `.cache/pypoe2/1.0.0.2.5` |
| Cache size | 212 files, 709.5 MB |
| Pages | 30,968 |
| Stream bytes | 23,438,688 |
| SHA-256 | `9a76ab00e75d005f3da9387584f1834f292017dfde910539edd5e9942faa1c2e` |
| Page list | `.cache/pypoe2/1.0.0.2.5/pages.jsonl` |
| Page list SHA-256 | `fc5f2c0168c34f978dff87ad5ed15427e9b62028bdf6bb91fb5fa99bfa05c241` |

## Difference from 1.0.0.1

The 1.0.0.1 build is gone from the CDN. Its last record was 30,876 pages,
24,064,705 bytes and
`cbe4131690140083747e010fd8bb49e7f2a336b8a3eb9fc2f0247015f4e2dc4e`.

The 1.0.0.2.6 run (same output as 2.5) has **92 more pages** and **626,017 fewer bytes**.

* The run writes 18,697 `Modifier:` pages. ExileData's 1.0.0.2.5 `mods.json`
  also has 18,697 records, so this is the full mod table.
* The run includes `Uncut Skill Gem`, `Uncut Skill Gem (quest item)`,
  `Uncut Spirit Gem` and `Uncut Support Gem`. The old code produced the same
  four pages on the 1.0.0.2.5 data, so they are not a data-only addition. They
  were missing from the new run before `7c0a12f9` and are present now.
* **2,226 pages changed text layout only.** Their template fields use the
  current order and 4-space indent instead of padded columns. A normalized
  line-by-line comparison of all 2,226 pages found **0 value changes**. This
  comes from the wiki refactors in the 49 commits before this pass, not from
  the hotfix.

The old 1.0.0.1 run's per-builder counts were not recorded, and its cache and
page list are gone. The exact split of the 92 new pages is therefore
**inferred**, not proven: it is consistent with the full mod table and the item
pages above. This inference is accepted. From now on a split is recorded only
when the saved page list proves it. Without a page list, accept it only when
every page can be named from builder evidence, and say so here.

The hotfix itself changed no exported text. ExileData's 1.0.0.2.4 and
1.0.0.2.5 archives differ only in `trade_stats` metadata and build stamps.
Hotfix 3 fixed server and client behaviour (Earthquake aftershocks, Ravenous
Swarm, instance and client crashes); it did not change a page value.

## PoE 1 3.30.0.9 baseline

The PoE 1 gate runs twelve page outputs and thirteen Lua modules with a saved
page list. It never writes images or wiki pages.

| Item | Value |
| --- | --- |
| Game | PoE 1 |
| Patch | **3.30.0.9** |
| Cache | `.cache/pypoe/3.30.0.9` |
| Command | `.venv/bin/python tools/release/poe1_hash.py --patch 3.30.0.9` |
| Pages | **78,220** |
| Failures | **0** |
| Stream bytes | **123,818,163** |
| SHA-256 | `cdbbde8ece971c5c6be1d4a331c22c515eba29d86b1474b26cf08de963eed0e7` |
| Page list | `.cache/pypoe/3.30.0.9/pages.jsonl` |
| Page list SHA-256 | `aa21c1cfc20cee810367e315facd056b170cb13a702c34396c832921e3f36bcc` |
| Schema | `generated` |

The full download is 983 DAT tables plus the translation, item and passive
graph files the builders read. A plain `pypoe data download 3.30.0.9 --game 1`
fetches that set. The gate takes about five minutes on this host. It pins the
`generated` schema; use `--schema stable` for the bundled stable schema.

## Retired 0.5.5.10 baseline

The 0.5.5.10 gate is **retired**. The game data is no longer on the CDN, so the
baseline cannot be reproduced. No new 0.5.5.10 number is recorded.

The last measured record is kept for history:

| Item | Value |
| --- | --- |
| Patch | 0.5.5.10 |
| Pages | 27,927 |
| Failures | 0 |
| Stream bytes | 22,484,886 |
| SHA-256 | `39dfd498744503f8f48ff0f73a30cc69c56569a4128c357768c3bce7c5e30b1c` |
| CPU minimum | 156.187 s |

## Superseded 1.0.0.1 record

This record was measured before the current builder refactors. It is kept for
history and for the difference table above.

| Item | Value |
| --- | --- |
| Patch | 1.0.0.1 |
| Pages | 30,876 |
| Failures | 0 |
| Stream bytes | 24,064,705 |
| SHA-256 | `cbe4131690140083747e010fd8bb49e7f2a336b8a3eb9fc2f0247015f4e2dc4e` |

## Writing pages

`pypoe export all --patch 1.0.0.2.6 -o DIR` writes each rendered page to `DIR`
as a `.wiki` file and writes `pages.jsonl` and the length-prefixed
`pages.stream`. The stream is the same record format as the dry-run hash, so
the printed `WROTE ... SHA256 ...` value must equal the `PAGE_HASH` value for
the same patch. `DIR` must be empty or absent; the command refuses a non-empty
folder so stale pages cannot mix with a new export. A run with failures prints
`INCOMPLETE` instead of `WROTE`. The option never contacts the wiki.

## What the hash covers

The stream has one record per page candidate, in builder order:

1. a 4-byte unsigned little-endian length of the UTF-8 title;
2. the UTF-8 title;
3. a 4-byte unsigned little-endian length of the UTF-8 rendered text;
4. the UTF-8 rendered text.

The SHA-256 of all records is the page hash. Timing, peak memory, console
messages and wiki metadata are not in the stream.

The command is always the full `pypoe export all` run.

## How to read it

A run with 30,968 pages and this hash has the same rendered output. A different
hash means the output changed; find the cause before you keep the change. A
different time or peak memory with the same hash is a speed change only.

Older recorded hashes came from other trees or other stream formats. Do not
compare them with this baseline.

## CPU baseline

Measured at `b0c4168c` on 2026-12-12 10:30 with three runs in one process on
the 1.0.0.2.6 cache:

| Run | Wall s | CPU s | Peak RSS MB |
| --- | ---: | ---: | ---: |
| 1 | 31.977 | 32.114 | 657.2 |
| 2 | 31.856 | 31.973 | 1,004.3 |
| 3 | 33.042 | 33.239 | 1,008.5 |

**CPU median: 32.114 s. CPU minimum: 31.973 s. CPU limit (+10%): 35.170 s.**
Use the first run for a clean RSS. Compare CPU seconds from now on.

The old code at `d7bf4f43` measured 32.075, 31.531 and 33.189 s in the same
window. Its minimum was 31.531 s, so the new tree is 1.4% slower, inside the
noise. A 29.077 s limit made from a quiet-window 26.434 s run failed while the
old code also failed; that is host load, not a regression.

This host is shared, so a single run is not evidence. The rule is:

1. Measure three runs on the current tree and three on the old commit in the
   same window.
2. Record the **minimum of the new run** as the baseline.
3. Set the limit to 10% over that minimum.
4. A failed guard is a code regression only when the new tree is more than 10%
   slower than the old tree measured back to back. Otherwise re-baseline and
   write the reason here.

Do not lower the baseline from a quiet outlier. The guard must work under the
normal shared-host load. Re-baseline at the start of a turn if the load changes,
and keep the paired old-code numbers with the new baseline.

```bash
.venv/bin/python tools/release/bench_wiki.py --patch 1.0.0.2.6
```

The benchmark prints `BENCH_GUARD ... passed=...` and exits nonzero above the
limit, so the guard is enforced by the command.

```bash
.venv/bin/python tools/release/bench_wiki.py --patch 1.0.0.2.6
```

The benchmark prints `BENCH_GUARD ... passed=...` and exits nonzero above the
limit, so the guard is enforced by the command.
