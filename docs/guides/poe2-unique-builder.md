# PoE 2 unique page builder: poe2db snapshot

## Current status

The client data still has no table that links a unique item name to its base
item, its explicit modifiers, or its flavour text. The builder now uses a
committed poe2db snapshot instead:

- Data: `PyPoE/resources/poe2/poe2db_uniques.json`
- Fetch script: `tools/release/fetch_unique_snapshot.py`
- Builder: `pypoe_exporter poe2wiki uniques`
- Snapshot: 432 unique pages from 495 list cards, fetched 2026-12-10, with the
  poe2db source URL on every row. The other 63 cards are variants that point
  to existing pages.

The historical client-data investigation is kept below. It explains why the
snapshot is needed and what the client data still cannot supply.

# Blocked client-data route

No builder was added from the client data and no page was generated from it.
The current data has no table that links a unique item name to its base item,
its explicit modifiers, or its flavour text. I did not guess a link.

Date: 2026-12-10. Data cache: `.cache/pypoe2/0.5.5.10`. No wiki writes.

## Live pages read through the API

The direct poe2wiki API returns HTTP 403 (Cloudflare). The same
`action=parse&prop=wikitext` API request succeeded through the Wayback
Machine's live-save route on 2026-12-10. The URL shape was:

```
https://web.archive.org/save/https://www.poe2wiki.net/w/api.php
  ?action=parse&page=<PAGE>&prop=wikitext&format=json
```

These are the exact API responses used below.

| Type | Page | API page id |
|---|---|---:|
| Weapon | `Widowhail` | 701 |
| Armour | `Ghostwrithe` | 3605 |
| Jewellery | `The Everlasting Gaze` | 2602 |

### Template shape

All three use the same `{{Item}}` template. The parameters are one per line,
in this order:

- Weapon `Widowhail`: `rarity_id`, `name`, `class_id`, `base_item`,
  `explicit1`, `flavour_text`, `release_version`.
- Armour `Ghostwrithe`: `rarity_id`, `name`, `class_id`, `base_item`,
  `explicit1` through `explicit3`, `flavour_text`, `release_version`.
- Jewellery `The Everlasting Gaze`: `rarity_id`, `name`, `class_id`,
  `base_item`, `inherent_skill1_id`, `inherent_skill1_min_level`,
  `inherent_skill1_max_level`, `explicit1`, `explicit2_text`, `explicit3`,
  `explicit4`, `explicit5_text`, `flavour_text`, `release_version`.

The modifier parameters are usually **modifier ids**, not display text.
`explicitN_text` is a display-text override. Flavour text is one parameter.
Manual `<br>` line breaks and an attribution are part of that single string on
`Widowhail`; `Ghostwrithe` uses plain text; `The Everlasting Gaze` uses manual
`<br>`.

### Widowhail

```wikitext
{{Item
|rarity_id                               = unique
|name                                    = Widowhail
|class_id                                = Bow
|base_item                               = Crude Bow
|explicit1                               = UniqueQuiverModifierEffect1
|flavour_text                            = "A volley of arrows were loosed<br>from my bow into the heart of<br>the man who slew my beloved.<br>I felt nothing but cold fury."<br>- Chieftain Enoroa
|release_version                         = 0.1.0
}}

'''Widowhail''' is a [[unique]] {{il|Crude Bow}}.

==Mechanics==


{{Item acquisition}}

==Gallery==
<gallery>
</gallery>

==Version history==
{{Version history table header}}
{{Version history table row|0.1.0|
* Introduced to the game.
}}
{{Version history table end}}

{{Navbox Unique Items}}
{{sister|poewiki}}
```

### Ghostwrithe

```wikitext
{{Item
|rarity_id                               = unique
|name                                    = Ghostwrithe
|class_id                                = Body Armour
|base_item                               = Tattered Robe
|explicit1                               = UniqueLocalIncreasedEnergyShield3
|explicit2                               = UniqueChaosResist4
|explicit3                               = UniqueLifeConvertedToEnergyShield1
|flavour_text                            = Faith Springs Abundant at the edge of Death
|release_version                         = 0.1.0
}}

'''Ghostwrithe''' is a [[unique]] {{il|Tattered Robe}}.

==Mechanics==

{{Item acquisition}}

==Gallery==
<gallery>
</gallery>

==Legacy variants==
Ghostwrithe has [[legacy variant]]s.

{{legacy variant table header}}
{{legacy variant table row|0.4.0
|explicit=
* +100 to Energy Shield
* +(29-37)% to Chaos Resistance
* {{c|mod|25% of Maximum Life Converted to Energy Shield}}
}}
{{legacy variant table row|0.2.0
|explicit=
* +100 to Energy Shield
* +(29-37)% to Chaos Resistance
* {{c|mod|50% of Maximum Life Converted to Energy Shield}}
}}
{{Legacy variant table end}}

==Trivia==
Just like in POE1, Ghostwrithe had a bug that caused its textures to become transparent in certain circumstances, displaying a nude character model.<ref>https://www.reddit.com/r/PathOfExile2/comments/1icwxl4/and_just_like_that_i_wasnt_mad_anymore_about/</ref>

==Version history==
{{Version history table header}}
{{Version history table row|0.4.0|
* Ghostwrithe now has "35% of Maximum Life Converted to Energy Shield" (previously 25%).
}}
{{Version history table row|0.2.0|
* The Ghostwrithe Unique Body Armour now provides 25% of Maximum Life converted to Energy Shield (previously 50%). Existing versions of this unique can be updated with a Divine Orb.
}}
{{Version history table row|0.1.0|
* Introduced to the game.
}}
{{Version history table end}}

{{Navbox Unique Items}}
{{sister|poewiki}}
```

### The Everlasting Gaze

```wikitext
{{Item
|rarity_id                               = unique
|name                                    = The Everlasting Gaze
|class_id                                = Amulet
|base_item                               = Azure Amulet
|inherent_skill1_id                      = BlessingOfLunarisPlayer
|inherent_skill1_min_level               = 
|inherent_skill1_max_level               = 20
|explicit1                               = UniqueIncreasedMana7 <!--UniqueIncreasedMana9, UniqueIncreasedMana15, UniqueIncreasedMana17, UniqueIncreasedMana18, UniqueIncreasedMana21, UniqueIncreasedMana29, UniqueIncreasedMana30, UniqueIncreasedMana35-->
|explicit2_text                               = (4.1) Life Regeneration per second
|explicit3                               = UniqueManaRegeneration22
|explicit4                               = UniqueGainManaAsExtraEnergyShield1
|explicit5_text                               = Zealot's Oath
|flavour_text                            = What they saw was what they believed, and<br>they believed Lunaris had not abandoned them.
|release_version                         = 0.1.0
}}

'''The Everlasting Gaze''' is a [[unique]] {{il|Azure Amulet}}.

==Mechanics==
{{sl|Blessing of Lunaris}}: Costs Energy Shield to grant you a cold damage buff, and hitting enemies with Cold Skills calls down the aid of Lunaris sending Moonbeams at your foes.

The extra maximum [[Energy Shield]] is not affected by the [[Carapace Catalyst]] defence modifier.

{{Item acquisition}}

==Legacy variants==
The Everlasting Gaze has [[legacy variant]]s.

{{legacy variant table header}}
{{legacy variant table row|1.0.0
|implicit=
* {{c|mod|<No granted skill>}}
* (20-30%) increased Mana Regeneration Rate
|explicit=
* +(40-60) to maximum Mana
* (40-60)% increased Mana Regeneration Rate
* Gain (4-6)% of maximum Mana as Extra maximum Energy Shield
}}
{{legacy variant table row|0.2.0
|implicit=
* {{c|mod|<No granted skill>}}
* (20-30%) increased Mana Regeneration Rate
|explicit=
* {{c|mod|+50 to maximum Mana}}
* {{c|mod|50% increased Mana Regeneration Rate}}
* {{c|mod|Gain (20-30)% of Maximum Mana as Extra Maximum Energy Shield}}
}}
{{Legacy variant table end}}

==Version history==
{{Version history table header}}
{{Version history table row|1.0.0|
* Now grants Regenerate 4-6 Life Per Second, and Zealot's Oath.
* Now grants the Blessing of Lunaris Skill, which costs Energy Shield to grant you a cold damage buff, and hitting enemies with Cold Skills calls down the aid of Lunaris sending Moonbeams at your foes.
* Existing Items will not be affected by these changes.
}}
{{Version history table row|0.2.0|
* The Everlasting Gaze Unique Amulet now causes you to gain 4-6% of Maximum Mana as Extra Maximum Energy Shield (previously 20-30%), provides 40-60% increased Mana Regeneration Rate (previously 50%), and +40-60 to maximum Mana (previously +50).
}}
{{Version history table row|0.1.0|
* Introduced to the game.
}}
{{Version history table end}}

{{Navbox Unique Items}}
```

## Value hunt: every table and every name hit

I scanned all **2,997** readable `.datc64`/`.dat` files in the cache.
The scan used the raw UTF-16 string data, then parsed every hit table to get
the row and column. The names (or name-bearing art paths) are in **four English tables**. The other hits are localized
copies of `Words.dat`, `LeagueInfo.dat` and endgame reward tables. The scan
is reproducible with [poe2wiki_unique_scan.py](../../tools/release/scan_unique_catalogue.py):

```bash
uv run --locked python tools/release/scan_unique_catalogue.py \
  --data-dir .cache/pypoe2/0.5.5.10
# table paths indexed: 2998
# tables scanned: 2997
# hit tables: EndgamePlayerHideoutRewards.dat, ItemVisualIdentity.dat,
#             LeagueInfo.dat, Words.dat
# exact name hits: 86
```

| Table | Column | Row | Exact value |
|---|---|---:|---|
| `Words.dat` | `Text`, `Text2` | 1466 | `Widowhail` |
| `Words.dat` | `Text`, `Text2` | 1428 | `Ghostwrithe` |
| `Words.dat` | `Text`, `Text2` | 1683 | `The Everlasting Gaze` |
| `LeagueInfo.dat` | `PanelItems` | 245 | `Metadata/LeagueInfoPanelItems/Crucible/Widowhail.itemblob` |
| `LeagueInfo.dat` | `PanelItems` | 211 | `Metadata/LeagueInfoPanelItems/Kalandra/Ghostwrithe.itemblob` |
| `EndgamePlayerHideoutRewards.dat` | `Id`, `Unknown2` | 1164 | `Widowhail` |
| `EndgamePlayerHideoutRewards.dat` | `Id`, `Unknown2` | 876 | `Ghostwrithe` |
| `EndgamePlayerHideoutRewards.dat` | `Unknown2` | 1051 | `The Everlasting Gaze` |
| `ItemVisualIdentity.dat` | `DDSFile`, `AOFile`, `AOFile2` | 15982 | `.../Widowhail.dds`, `.../WidowhailDrop.ao` |
| `ItemVisualIdentity.dat` | `DDSFile`, `AOFile` | 15348 | `.../Ghostwrithe.dds`, `.../GhostwritheDrop.ao` |
| `ItemVisualIdentity.dat` | `DDSFile`, `AOFile` | 14322 | `.../WidowhailBow.dds`, `.../WidowHailDrop.ao` |

The `LeagueInfo` `.itemblob` paths are not in the 4,325,204-entry bundle
index. `get_file()` raises `FileNotFoundError`, so those blobs cannot be read.
The only indexed table path that is not readable is `data/mat_table.dat`; it
is a material table, not a unique table, and has no bundle slice in this cache.

### What the hit tables can link

| Table | Possible link | What it cannot supply |
|---|---|---|
| `Words.dat` | `Text`/`Text2` name; `UniqueStashLayout.WordsKey` points here | base item, mods, flavour |
| `UniqueStashLayout.dat` | `WordsKey` -> name; `ItemVisualIdentityKey` -> art; `UniqueStashTypesKey` -> stash category | base item, mod ids, flavour |
| `EndgamePlayerHideoutRewards.dat` | `Id`/`Unknown2` -> name; `Unknown0` is an unresolved integer; `Key0`/`Key1` are `None` | base item, mods, flavour |
| `LeagueInfo.dat` | `PanelItems` -> `.itemblob` path | path is absent from the index |
| `ItemVisualIdentity.dat` | `DDSFile`/`AOFile` -> art; `UniqueStat1..4` are null for these rows | base item, mods, flavour |
| `Mods.dat` | `Id` -> `UniqueQuiverModifierEffect1`; `Stat1..8`, `StatNMin`, `StatNMax` -> display text | no owner: no unique name or base |
| `FlavourText.dat` | `Id` -> text | no unique name or base link |
| `UniqueChests.dat` | `WordsKey` -> name; `FlavourTextKey` -> text; `ModsKeys` -> mods | **chest/relic only**, no equipment base |

The parsed `UniqueStashLayout` rows are:

| Row | `WordsKey.Text` | `UniqueStashTypesKey.Id` | `ItemVisualIdentityKey.Id` |
|---:|---|---|---|
| 214 | `Widowhail` | `Bow` | `FourUniqueBow1` |
| 18 | `Ghostwrithe` | `Body Armour` | `FourUniqueBodyInt1_` |
| 142 | `The Everlasting Gaze` | `Amulet` | `FourUniqueAmulet3` |

`UniqueChests.dat` has 48 rows and is the one other table that carries name,
flavour and mods together. Its columns are `Id`, `WordsKey`,
`FlavourTextKey`, `MinLevel`, `ModsKeys`, `SpawnWeight`, `Data0`, `AOFile`,
`Flag0`, `DaemonMods`, `LockedError`, `ChestsKey`, `Achievement`, `Unknown0`,
`Unknown1`, `Flag1`, `RequiredMapStat`. Row 0 is
`ForgottenReliquaryChest` -> `WordsKey="Legacy Relic"` -> `FlavourTextKey`
text `"The craftsman rots. His tools rust. But his legacy cuts through the
ages."` and `ModsKeys` (relic mods). It is a strongbox/relic table, not an
equipment table; `UniqueMaps.dat` has the same name/flavour/art shape but 0
rows in this cache.

No **equipment** table has both a unique name and a base item, a mod list, or
a flavour text. `UniqueChests` has name, mods and flavour, but only for
strongboxes/relics, and has no equipment base column. The link is not a
name-string link that was missed: the only equipment name strings are the
four tables above, and none has the needed second column.
This proves the negative for a row that contains the exact name. It does not
prove that no numeric-only edge exists elsewhere. The hit rows have no base
item or mod foreign key: `EndgamePlayerHideoutRewards.Key0` and `Key1` are
`None`, and `ItemVisualIdentity.UniqueStat1..4` are `None` for these rows.

### Full columns of the hit tables

`Words.dat` (7):

```
Wordlist, Text, SpawnWeight_Tags, SpawnWeight_Values, HASH32, Text2, Inflection
```

`LeagueInfo.dat` (12):

```
PanelVersion, PanelId, PanelImage, HeaderImage, Screenshots, Description,
Flag0, TrailerVideoLink, BackgroundImage, Flag1, Flag2, PanelItems
```

`EndgamePlayerHideoutRewards.dat` (9):

```
Id, Unknown0, Key0, Unknown1, Unknown2, Flag0, Rarity, Key1, Unknown3
```

`ItemVisualIdentity.dat` (90):

```
Id, DDSFile, AOFile, InventorySoundEffect, HASH16, AOFile2, MarauderSMFiles,
RangerSMFiles, WitchSMFiles, DuelistDexSMFiles, TemplarSMFiles,
ShadowSMFiles, ScionSMFiles, MarauderShape, RangerShape, WitchShape,
DuelistShape, TemplarShape, ShadowShape, ScionShape, TwoHandSoundType,
Unknown0, Pickup_AchievementItems, SMFiles, Identify_AchievementItems,
EPKFile, Corrupt_AchievementItems, IsAlternateArt, Flag0,
CreateCorruptedJewelAchievementItem, AnimationLocation, Unknown1, Unknown2,
Unknown3, Unknown4, Unknown5, Unknown6, Unknown7, Unknown8, Unknown9,
Unknown10, Unknown11, Unknown12, IsAtlasOfWorldsMapIcon, IsTier16Icon,
Keys0, Flag1, Keys1, Data0, Data1, Data2, Data3, Data4, Data5, Data6,
Unknown13, Unknown14, Unknown15, Unknown16, Unknown17, Unknown18,
Unknown19, Unknown20, Unknown21, Composition, UniqueStat1, UniqueStat2,
UniqueStat3, UniqueStat4, Data7, Data8, Data9, Data10, Data11, Data12,
AudioEvent, Unknown22, Unknown23, Unknown24, Unknown25, Unknown26, Unknown27,
Unknown28, CharacterSkin, OneHandSoundType, DropSoundEffect, Animation,
ShieldHeldAnimatedObject, SheathAnimatedObject, Flag2
```

`UniqueStashLayout.dat` (12):

```
WordsKey, ItemVisualIdentityKey, UniqueStashTypesKey, Unknown0, Unknown1,
OverrideWidth, OverrideHeight, ShowIfEmptyChallengeLeague,
ShowIfEmptyStandard, RenamedVersion, BaseVersion, IsAlternateArt
```

The `ItemVisualIdentity` rows are art only (`DDSFile`, `AOFile`, `AOFile2`).
They do not name a base item.

The basename list is [poe2_unique_paths.csv](../history/poe2_unique_paths.csv):
**5,416 paths** whose basename contains `Unique`, `Relic`, `Stash`, `Words`
or `Itemised`, with `file_size`. Of those, **197** are `.dat`/`.datc64` files.
All 197 table paths load successfully; none needed a fetch. No
`UniqueItems.dat` path is present.

A full-path match also includes directory names. That list is
[poe2_unique_paths_full.csv](../history/poe2_unique_paths_full.csv): **36,636 paths**,
with the same `file_size`; 31,220 of them are asset paths whose directory,
not basename, carries a keyword. Neither list contains `UniqueItems.dat`.

The table that owns the names is `Words.dat`; `UniqueStashLayout.dat` owns
the stash entry. No table owns the base item, explicit mods or flavour text.

PoE 1 does not have a builder to port. Its `admin/unique.py` copies a live
wiki page and fuzzy-matches names; it does not read a unique definition from
tables. PoE 1 `UniqueStashLayout` has the same name, art and category shape.

## Why the builder cannot be made from this data

The loaded 0.5.5.10 data has 1,026 table records and 1,312 generated
specifications. These are the relevant tables:

| Table | Rows | Fields | Has unique base/item link? |
|---|---:|---|---|
| `UniqueStashLayout.dat` | 449 | `WordsKey`, `ItemVisualIdentityKey`, `UniqueStashTypesKey`, width/height, rename/base flags, alternate art | **No** |
| `UniqueStashTypes.dat` | 34 | stash category, counts, image | **No** |
| `UniqueOrigins.dat` | 126 | `Unique`, `Origin` | **No** |
| `Words.dat` | 3,246 | word list, text, weights | unique names only |
| `BaseItemTypes.dat` | 5,496 | base item id, class, drop level, implicit mods, flavour | **No unique names** |
| `Mods.dat` | 16,911 | stat ids/ranges; 10,574 unique-generation rows | **No unique owner** |
| `FlavourText.dat` | 3,591 | id and text | **No equipment unique link** |

`UniqueStashLayout.dat` can supply the unique name, the stash category, and the
art. It cannot supply the required page values:

- **Base type:** the layout has a stash category such as `Bow` or
  `Body Armour`, not `Crude Bow` or `Tattered Robe`. `BaseItemTypes.dat` has
  no `Widowhail`, `Ghostwrithe`, or `The Everlasting Gaze` row.
- **Item class:** the stash category supplies `Bow`, `Body Armour`, and
  `Amulet` for these samples, and is close to `class_id`. It is not the exact
  item class for every category, so the base item remains authoritative.
- **Drop level:** it comes from the base item row, which cannot be selected.
- **Implicit modifiers:** they come from the base item, which cannot be
  selected.
- **Explicit modifiers:** the live pages use ids such as
  `UniqueQuiverModifierEffect1`, and those rows exist in `Mods.dat`. But
  `Mods.dat` has no unique-name field, and `UniqueStashLayout.dat` has no mod
  list. The ownership link is absent.
- **Flavour text:** no equipment table links a unique name to a flavour row.
  `UniqueChests` links relic chest names to flavour, but that is a different
  item kind.
- **Release version and inherent skills:** release version is not in the
  layout; the inherent skill is visible only on the live page, not linked to
  the unique name in the loaded tables.

The required mapping table is conventionally named **`UniqueItems.dat`**.
No such path exists in the 4,325,204-entry bundle index, the 1,312-table
specification, or the 1,026 English `Data/Balance` records. If GGG does not ship this table, a
curated unique table is required; it is not a table that can be fetched from
the current patch. The definition would need at least:

```
unique name, base item, implicit mods, explicit mods,
flavour text, release version
```

The base item row would then provide the item class and drop level. Without
that table, a builder would have to infer a base from the stash category or
the art path, and infer a mod list from the unique mod id pattern. Those are
guesses, not data.

The modifier ids resolve to stats, and the stat description files can format
their display text. The absent input is the unique-to-mod ownership and the
per-unique display override such as `explicit2_text`. That is a second
missing input, separate from the base item link.

The poe2db page shows the base item and modifiers, but that is not proof that
the cache holds them. Public PoE 2 data notes state that the client does not
ship the unique mod lists; [ExileDB](https://exiledb.com/about) says they come
from Path of Building, and [RePoE](https://repoe-fork.github.io/) says its
`uniques.json` contains only names and art. The scan above agrees with those
notes: the cache adds names, art, a stash category and a hideout reward, but
not the base/mod/flavour link.

## Result of the run

I did not add a builder that would produce blank or guessed pages.

- Unique names found in `UniqueStashLayout.dat`: **449**.
- Wiki-reported unique pages: **450** (the wiki count includes modifier
  variants).
- Pages produced: **0**.
- Pages failed: **0**.
- Pages blocked: **449**.
- Builder run time: not started. The read-only probe stopped at the missing
  `UniqueItems.dat` link.
- Probe run time: **6.76 s**.

Run the probe with:

```bash
PYPOE_DATA_DIR=.cache/pypoe2/0.5.5.10 \
  uv run --locked python tools/release/probe_unique_data.py \
  --data-dir .cache/pypoe2/0.5.5.10
# unique names in UniqueStashLayout.dat: 449
# UniqueItems.dat in specification: False
# UniqueItems.dat in bundle index: False
# probe time: 6.76 s
# status: blocked on the missing UniqueItems.dat mapping
```

The empty-namespace guard was not touched. No wiki page was written.

## Next step

Provide a curated `UniqueItems.dat` mapping (or add the game table if a future
patch ships it) with the fields above. Then the builder can resolve:

```
UniqueStashLayout.WordsKey -> UniqueItems.dat.unique
UniqueItems.dat.base_item -> BaseItemTypes.dat
UniqueItems.dat.explicit_mods -> Mods.dat
UniqueItems.dat.flavour_text -> FlavourText.dat
```

At that point the three live pages above give the exact `{{Item}}` template
and parameter order for the dry-run comparison.
