# PoE 2 0.5.5.10 dry run

Offline run on 2026-12-10 against the full `0.5.5.10` data cache. No wiki
connection was opened and no page was written.

- Data: `.cache/pypoe2/0.5.5.10` (`Bundles2/_.index.bin` and the
  `Data/Balance/*.datc64` bundles)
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
| items | 1,625 | 1,623 | 2 | 0 | 49 s |
| mods | 16,911 | 16,490 | 421 | 0 | 32 s |
| passive | 8,424 | 8,411 | 13 | 0 | 32 s |
| alternate passive | 76 | 76 | 0 | 0 | 30 s |
| area | 421 | 411 | 10 | 0 | 21 s |
| skill gems | 1,148 | — | — | 1,148 | 63 s |
| incursion rooms | 0 | 0 | 0 | 0 | 19 s |
| Lua modules (7 builders) | 13 | 6 | 7 | 0 | 137 s |
| **Writable total** | **27,470** | **27,017** | **453** | **0** | **383 s** |
| **All generated** | **28,618** | | | **1,148** | |

Total run time: **383 seconds** (6 min 23 s), measured as the sum of one
cold process per builder. Index loading is included in each builder's time.
The Lua subtotal covers `ot`, `minimap`, `keywords`, `tags`, `gemtags`,
`monster`, and `packs`.

One run would therefore touch **27,470 pages**: **27,017 updates** and
**453 creates**. Another **1,148 `Skill:` pages** are generated but cannot be
written because that namespace has no pages on poe2wiki.

## What cannot be touched

- **1,148 `Skill:` pages.** The guard refuses them in normal and dry-run
  output. Proof: `skill by_gem name Fireball -w --wiki-dry-run` exits 0 and
  prints `Refusing dry-run output for Skill:FireballPlayer: its namespace is
  empty on poe2wiki.` The support gem path is generated the same way.
- **2 item pages fail.** The records are in the failure table below. The item
  builder exits 0 and writes the other 1,623 pages.
- **1 item record is skipped before a page exists.** It has an empty name, so
  there is no valid page title.
- **Incursion rooms: 0 pages.** `Data/Balance/IncursionRooms.datc64` is absent
  from 0.5.5.10. The builder reports the absence and exits 0.
- **Lua schema drift is skipped, not failed.** Missing columns and absent
  tables (`NecropolisPacks`, `ItemisedNecropolisPacks`,
  `MagicMonsterLifeScalingPerLevel`, `RareMonsterLifeScalingPerLevel`,
  `MonsterResistancesKey`) are omitted; the remaining modules are emitted.
- **Existing pages the builders do not generate:** 349 `Modifier:` pages,
  400 `Passive Skill:` pages, 43 `Area:` pages, and 6,599 main-namespace
  titles. These are outside the current record sets or use titles the
  builders do not produce; they are not delete proposals.

## Failed pages

Every page failure, one line per record:

```
items | Desert Rune | Metadata/Items/SoulCores/RuneFire | SoulCore | KeyError: slice(2746270, 2746822, None) - bundle data is shorter than the index offset
items | Waystone (Tier 1) | Metadata/Items/Maps/MapKeyTier1 | Map | KeyError: slice(2719855, 2722619, None) - bundle data is shorter than the index offset
items | Rite of the Nameless Fragment | Metadata/Items/MapFragments/RiteOfTheNamelessFragment | MapFragment | skipped: empty item name, so no page title
```

All other builders completed with no page-level errors.

The two slice failures come from a truncated bundle in the local cache, not
from a missing table: the index record points past the end of the decompressed
bundle. A clean re-fetch of that bundle should remove them.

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
`RipwireArrow`, which has no `SkillGems` row, also prints without a crash.

## Fetch proof

The fetch script has a PoE 2 mode that uses
`https://patch-poe2.poecdn.com/<patch>/Bundles2`, reads table paths from
`Data/Balance`, and handles `.datc64` files. The patch is a parameter.

Fresh-cache proof:

```bash
rm -rf /tmp/pypoe2-fetch-proof2
poetry run python scripts/fetch_poe_data.py \
  --poe2 --patch 0.5.5.10 \
  --cache /tmp/pypoe2-fetch-proof2 \
  --tables BaseItemTypes
```

Result: exit 0 in 4 s; cache ready with 2 files and 111.3 MB (the index is
most of that size). The script verified the bundle before writing the
manifest.

Reading the fetched table through the bundle and index gave:

```
rows 5496, stride 360, first row "Blacksmith's Whetstone"
```

A second run against the same cache reports `cache complete` and downloads
nothing.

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

# fetch into a fresh cache
poetry run python scripts/fetch_poe_data.py --poe2 --patch 0.5.5.10 \
  --cache /tmp/pypoe2-fetch-proof2 --tables BaseItemTypes
```

No credential, cookie, page text, or wiki write is part of this run.
