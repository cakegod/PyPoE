# PoE 2 0.5.5.10 dry run

Offline run on 2026-12-10 against the full `0.5.5.10` data cache. No wiki
connection was opened and no page was written.

- Data: `.cache/pypoe2/0.5.5.10` (`Bundles2/_.index.bin` and the data-only
  bundles)
- Builders: `items`, `mods`, `passive`, `alternate_passive`, `area`,
  `skill by_gem`, `incursion rooms`, and every `lua` module
- Audit helper: `scripts/poe2wiki_pages.py` replaces `WikiHandler.handle` with
  a local collector, so the builders generate their normal text but never
  contact the wiki
- Wiki comparison: live `allpages` title snapshot from 2026-12-10,
  34,577 titles (namespaces 0, 828, 10002, 10004, 10006, 10010, 10012)

Counts are title-based. "Update" means the generated title already exists on
poe2wiki; "create" means it does not. The empty-namespace guard still applies,
so the blocked pages below are not creates.

## Result

| Builder | Generated pages | Update | Create | Blocked | Time |
|---|---:|---:|---:|---:|---:|
| items | 1,627 | 1,625 | 2 | 0 | 55 s |
| mods | 16,911 | 16,490 | 421 | 0 | 32 s |
| passive | 8,424 | 8,411 | 13 | 0 | 32 s |
| alternate passive | 76 | 76 | 0 | 0 | 30 s |
| area | 421 | 411 | 10 | 0 | 21 s |
| skill gems | 1,148 | — | — | 1,148 | 63 s |
| incursion rooms | 0 | 0 | 0 | 0 | 19 s |
| Lua modules (7 builders) | 13 | 6 | 7 | 0 | 137 s |
| **Writable total** | **27,472** | **27,019** | **453** | **0** | **389 s** |
| **All generated** | **28,620** | | | **1,148** | |

Total run time: **389 seconds** (6 min 29 s), measured as the sum of one
cold process per builder. Index loading is included in each builder's time.
The Lua subtotal covers `ot`, `minimap`, `keywords`, `tags`, `gemtags`,
`monster`, and `packs`.

## One-process run

`pypoe_exporter poe2wiki all --wiki-dry-run --wiki-titles
/tmp/poe2wiki_titles.json` ran the working builders in one process on
0.5.5.10. It rendered every page and took **189.3 s**. It peaked at
**5,256.2 MB** and produced **27,495 pages**: **520 new** and **26,975
updates**, with **0 failures**.
The 2026-12-10 title snapshot was used for the new/update split. Its SHA-256
is `d2850bc05d9ff7d46a465f1ea0da77fba74303cd6b8cdaf838eb44e851a40a6b`.
The skill gem builder is not run because its `Skill:` target namespace has no
pages; the old 389 s run included its 63 s and 1,148 blocked pages. The new
total also includes 23 ascendancy pages, so it is not a pure replacement of
the old 27,472 writable pages.

The old run over the same working builders (items, mods, passive, alternate
passive, area, incursion and Lua) took 55 + 32 + 32 + 30 + 21 + 19 + 137 =
**326 s**. The new run is **137 s faster** than that like-for-like total. The
full old 389 s total includes the 63 s skill-gem builder that `all` skips.

| Builder | Pages | New | Update | Failures | Time |
|---|---:|---:|---:|---:|---:|
| items | 1,627 | 2 | 1,625 | 0 | 103.8 s |
| mods | 16,911 | 482 | 16,429 | 0 | 24.9 s |
| passive | 8,424 | 15 | 8,409 | 0 | 35.0 s |
| alternate passive | 76 | 0 | 76 | 0 | 1.3 s |
| area | 421 | 10 | 411 | 0 | 3.9 s |
| incursion rooms | 0 | 0 | 0 | 0 | 1.3 s |
| Lua modules | 13 | 10 | 3 | 0 | 18.0 s |
| ascendancy | 23 | 0 | 23 | 0 | 1.3 s |
| **Total** | **27,495** | **520** | **26,975** | **0** | **189.3 s** |

The old table above is the earlier 389 s run. Its 27,472 / 27,019 / 453
counts are kept for comparison only; they are not the result of the new run,
and the new title matching normalizes MediaWiki first-letter case. The new
run's 520 creates and 26,975 updates depend on the snapshot named above.

## What cannot be touched

- **1,148 `Skill:` pages.** The guard refuses them in normal and dry-run
  output. Proof: `skill by_gem name Fireball -w --wiki-dry-run` exits 0 and
  prints `Refusing dry-run output for Skill:FireballPlayer: its namespace is
  empty on poe2wiki.` The support gem path is generated the same way.
- **1 item record is skipped before a page exists.** It has an empty name
  (`Metadata/Items/MapFragments/RiteOfTheNamelessFragment`), so there is no
  valid page title. This is not a page failure.
- **No page failures.** After the fresh full cache replaced the truncated
  local bundles, all 1,627 item pages rendered; every builder exited 0.
- **Incursion rooms: 0 pages.** `Data/Balance/IncursionRooms.datc64` is absent
  from 0.5.5.10. The builder reports the absence and exits 0.
- **Lua schema drift is skipped, not failed.** Missing columns and absent
  tables (`NecropolisPacks`, `ItemisedNecropolisPacks`,
  `MagicMonsterLifeScalingPerLevel`, `RareMonsterLifeScalingPerLevel`,
  `MonsterResistancesKey`) are omitted; the remaining modules are emitted.
- **Existing pages the builders do not generate:** 349 `Modifier:` pages,
  400 `Passive Skill:` pages, and 43 `Area:` pages. These are outside the
  current record sets or use titles the builders do not produce; they are not
  delete proposals.

## Failed pages

No page failed. One record was skipped before a page title existed:

```
items | Rite of the Nameless Fragment | Metadata/Items/MapFragments/RiteOfTheNamelessFragment | MapFragment | skipped: empty item name, so no page title
```

The first full run against the older local cache had two bundle-slice
failures (`Desert Rune` and `Waystone (Tier 1)`). Replacing that cache with
the fresh full fetch removed both; the clean rerun produced 1,627 pages and
zero `ITEM_ERROR` lines.

## Skill gem fix

`SkillParserShared._skill()` now receives the `skill_gem` record. A gem with no
`ItemExperienceType`, no `ExperienceProgression`, or no `SkillGems` row renders
without the missing fields instead of raising `TypeError`.

Proof, both with `--print` and no wiki:

| Gem | Output | `TypeError` | `ItemExperienceType` |
|---|---:|---:|---:|
| `Fireball` | 15,600 bytes, full skill page with level table | 0 | 0 |
| `AddedFireDamageSupport` | 1,510 bytes, support page | 0 | 0 |

`Fireball` now prints `active_skill_name = Fireball`, `skill_id =
FireballPlayer`, `level1 = 1`, and `level1_level_requirement = 0`.

## Fetch proof

The fetch script has a PoE 2 mode that uses
`https://patch-poe2.poecdn.com/<patch>/Bundles2`, resolves table paths from
`Data/Balance` (with `Data` as the fallback), and handles `.datc64` files.
The patch is a parameter. With no `--tables` argument, PoE 2 fetches every
table in the specification, so the first step tomorrow is one command:

```bash
rm -rf /tmp/pypoe2-fetch-all
poetry run python scripts/fetch_poe_data.py \
  --poe2 --patch 0.5.5.10 \
  --cache /tmp/pypoe2-fetch-all
```

Result on a fresh cache: exit 0 in 15-17 s; 128 files, 407.6 MB, covering
1,016 table records in 127 bundles. The script verified every bundle before
writing the manifest. `--tables` remains available for a smaller subset.

Reading the fetched table through the bundle and index gave:

```
rows 5496, stride 360, first row "Blacksmith's Whetstone"
```

A second run against the same cache reports `cache complete: ... (128 files)`
and downloads nothing. The manifest merges with the previous run, so a later
subset fetch does not forget the other tables.

## Reproduce

```bash
# one builder, offline, one PAGE line per generated page
poetry run python scripts/poe2wiki_pages.py poe2wiki items item \
  rowid 0 999999 -w --wiki-dry-run

# skill proof
poetry run pypoe_exporter poe2wiki skill by_gem name Fireball --print
poetry run pypoe_exporter poe2wiki skill by_gem name AddedFireDamageSupport --print

# guard proof (dry run, no connection)
poetry run pypoe_exporter poe2wiki skill by_gem name Fireball \
  -w --wiki-dry-run

# fetch every PoE 2 data table into a fresh cache
poetry run python scripts/fetch_poe_data.py --poe2 --patch 0.5.5.10 \
  --cache /tmp/pypoe2-fetch-all
```

No credential, cookie, page text, or wiki write is part of this run.
