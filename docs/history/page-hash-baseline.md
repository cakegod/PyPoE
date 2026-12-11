# PoE 2 wiki page hash baseline

This is the checkable output baseline for the 0.5.5.10 and 1.0.0.1 caches.
Use it to tell whether a run changed rendered output or only changed speed.

| Item | Value |
| --- | --- |
| Cache | `.cache/pypoe2/0.5.5.10` |
| Command | `poe2wiki --patch 0.5.5.10 all --wiki-dry-run` |
| Pages | **27,927** |
| Failures | **0** |
| Stream bytes | **22,484,886** |
| SHA-256 | `39dfd498744503f8f48ff0f73a30cc69c56569a4128c357768c3bce7c5e30b1c` |
| CPU minimum | **156.187 s** |
| CPU limit (+10%) | **171.806 s** |

## 1.0.0.1 baseline

This is the first baseline for the 1.0.0.1 cache. It is new game data, so the
page count, byte count and hash differ from 0.5.5.10 by design. The check is
zero failures and a repeatable hash, not equality with the old record.

| Item | Value |
| --- | --- |
| Cache | `.cache/pypoe2/1.0.0.1` |
| Command | `poe2wiki --patch 1.0.0.1 all --wiki-dry-run` |
| Pages | **30,876** |
| Failures | **0** |
| Stream bytes | **24,064,705** |
| SHA-256 | `cbe4131690140083747e010fd8bb49e7f2a336b8a3eb9fc2f0247015f4e2dc4e` |
| Wall time | 147.8 s |
| Peak RSS | 2,227.5 MB |

Reproduce the hash with:

```bash
.venv/bin/python tools/release/page_hash.py --patch 1.0.0.1
```

The command prints the normal builder summary and then:

```text
PAGE_HASH cbe41316... BYTES 24064705 PAGES 30876
```

For wall, CPU and RSS, run one benchmark:

```bash
.venv/bin/python tools/release/bench_wiki.py --runs 1 --patch 1.0.0.1
```

It prints a `BENCH` line. Its final guard still uses the 0.5.5.10 CPU limit, so
it can exit 1 for 1.0.0.1 even when all pages build. The 0.5.5.10 CPU guard is
not a limit for 1.0.0.1; the data and page count differ.

This record is one run on 2026-12-11. The hash was taken after the editorial
review fixes below. The earlier 1.0 record (`814eb32f...`, 24,596,849 bytes) was
taken before those fixes; its larger byte count included raw IDs and raw table
fields that no longer appear in user text.

### Resolved 1.0.0.1 input gaps

The 403 responses were temporary. The CDN now serves every named bundle, so the
fetch includes all `Metadata/Items/**/*.it` files and the Chayula league graph.
The named `SanctumKey.it` and `AbstractCurrency.it` files are cached.

* `PassiveSkills` has no reminder text column in 1.0. The old
  `ReminderStrings` path is 0.5.5.10 only; the 1.0 overlay drops the field and
  its `ReminderTextKeys` alias. No 1.0 page has passive reminder text because
  the game no longer ships it.
* `IncursionRooms.dat` is absent and was not renamed. `Incursion2Rooms.dat` is
  the different Incursion 2 mechanic and cannot fill the old room pages. The
  old builder and its registry entry are deleted.
* The five quantifiers now use 1.0 tables. `IndexableMonsterMods.Index` maps to
  a 0-based `Mods` row for the Headhunter and affinity names;
  `ConquerorsCurrencyTypes` supplies the reforge currency name. A stat range
  that covers several monster mods renders one `<Monster Mod>` placeholder
  instead of the old fake `(<unknown>-<unknown>)` range.
* `GrantedEffectStatSetsPerLevel.dat64` is 180 bytes per row in 1.0, not 185.
  The 1.0 overlay removes `Flag0` and `Unknown0`; without that, every skill and
  support gem failed to render. Gem pages are now produced with `pypoe item`
  because the bulk `all` run intentionally excludes the `Skill:` namespace.
* Ascendancy pages use the 1.0 `Name` column. The old `game_id` fallback wrote
  raw IDs such as `Duelist1` into the `name` parameter.
* Soul Core pages use `Rune` or `Soul Core` for `augment_type`, not the raw
  `augment_type_id`. This affected 315 pages.
* Wand, Staff and Sceptre base pages now read `AttributeRequirements.dat64`.
  The old class map skipped it, so e.g. `Searing Wand` showed no 80 Intelligence
  requirement.

## Writing pages

`--wiki-output DIR` writes each rendered page to `DIR` as a `.wiki` file and
writes `pages.jsonl` and the length-prefixed `pages.stream`. The stream is the
same record format as the dry-run hash, so the printed `WROTE ... SHA256 ...`
value must equal the `PAGE_HASH` value for the same patch. `DIR` must be empty
or absent; the command refuses a non-empty folder so stale pages cannot mix
with a new export. A run with failures prints `INCOMPLETE` instead of `WROTE`.
The option never contacts the wiki.

## What the hash covers

The stream has one record per page candidate, in builder order:

1. a 4-byte unsigned little-endian length of the UTF-8 title;
2. the UTF-8 title;
3. a 4-byte unsigned little-endian length of the UTF-8 rendered text;
4. the UTF-8 rendered text.

The SHA-256 of all records is the page hash. Timing, peak memory, console
messages and wiki metadata are not in the stream.

Reproduce with:

```bash
PYPOE_ALL_MEMORY=1 PYPOE_ALL_DEBUG=1 \
.venv/bin/python tools/release/page_hash.py --patch 0.5.5.10
```

The command prints the normal builder summary, then:

```text
PAGE_HASH 39dfd498... BYTES 22484886 PAGES 27927
```

## How to read it

A run with 27,927 pages and this hash has the same rendered output. A different
hash means the output changed; find the cause before you keep the change. A
different time or peak memory with the same hash is a speed change only.

The older recorded hashes (`5f190743...` and `fdabc609...`) came from harnesses
that are not in the repository or from a different stream. Do not compare them
with this baseline. This baseline was measured on 2026-12-11 from the tree after
the marker fix (`c6bb4490`).

## CPU baseline

Measured at `e2ea4c16` with the benchmark below, immediately before the typed
model commits. All three runs are in one process; the page hash held in each.

| Run | Wall s | CPU s | Peak RSS MB |
| --- | ---: | ---: | ---: |
| 1 | 163.165 | 164.021 | 1,859.7 |
| 2 | 176.332 | 177.243 | 2,506.9 |
| 3 | 155.686 | 156.187 | 2,508.6 |

**CPU median: 164.021 s. CPU minimum: 156.187 s. CPU limit (+10%): 171.806 s.**
Peak RSS grows after the first run because the process keeps caches; use the
first run for a clean RSS. Wall time is context only. Compare CPU seconds from
now on. Reject a commit whose three-run CPU minimum is above 171.806 s.
The benchmark prints `BENCH_GUARD ... passed=...` and exits nonzero above the
limit, so the guard is enforced by the command.

```bash
.venv/bin/python tools/release/bench_wiki.py --patch 0.5.5.10
```

The earlier 153.734 s baseline at `1557ad8d` used a different saved state and is
kept only as history. Do not compare it with this one.

## Refactor checkpoints

All rows are full `all --wiki-dry-run` runs. Pages (27,927), failures (0) and the
hash held in every row; the table records speed only.

| Commit | Change | Builder s | Peak MB | Wall s |
| --- | --- | ---: | ---: | ---: |
| `28192cdc` | baseline and hash tool | 144.1 | 1,861.6 | 149.6 |
| `a95d09f6` | read each base `.it` once | 145.6 | 1,861.3 | 151.6 |
| `d46a42ab` | `ensure_index` for repeated lookups | 174.8 | 1,861.7 | 180.8 |
| `6ce627fc` | cache names for conflict checks | 146.5 | 1,861.5 | 151.9 |

The `d46a42ab` run was on a slower shared VM: `items` took 72.1 s against
57.4 s at baseline, and every builder was slower. It did not add work; the
output hash stayed the same. The base `.it` and name-map changes remove real repeated work; the index and
tag paths were already mostly guarded before this work. The time differences
are within run-to-run noise, so this table does not claim a speed gain.

An instrumented HEAD run counted the work directly:

| Work | Lookups | Actual work |
| --- | ---: | ---: |
| Base `.it` files | 1,686 | 44 parses |
| Base item name filters | 1,654 | 1 map build |
| `BaseItemTypes.Name` builds | 1 | 1 (already guarded) |
| Tag handler builds | 1 per reader | 1 per reader (already guarded) |

The tag-handler setup was already cached once per reader; `67c22935` adds a
test for it and no production change. The `ensure_index` commit keeps the
repeated index calls honest; most of those call sites already checked the
index first, so it adds no measurable time.
