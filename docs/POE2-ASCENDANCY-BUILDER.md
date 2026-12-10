# PoE 2 ascendancy pages — data, template and dry run

Patch: **0.5.5.10**. Target wiki: `https://www.poe2wiki.net`.
No wiki write was made. The live pages were read with the Wayback route:

```
https://web.archive.org/save/https://www.poe2wiki.net/w/api.php
  ?action=parse&page=<PAGE>&prop=wikitext&format=json
```

## 1. Where ascendancies live

The ascendancy is one row in `Ascendancy.dat`. The class is a foreign key to
`Characters.dat`. The passive nodes are rows in `PassiveSkills.dat`; their
`Ascendancy` field points back to `Ascendancy.dat`. The starting node has
`IsAscendancyStartingNode=True`.

### `Ascendancy.dat`

**37 rows, 19 columns:**

```
Id, ClassNo, Character, CoordinateRect, RGBFlavourTextColour, Name,
FlavourText, OGGFile, PassiveTreeImage, TreeRegionVector, TreeRegionAngle,
BackgroundImage, Unknown0, Disabled, BaseAscendancy, UIArt, SelectSound,
ConfirmDownSound, ConfirmUpSound
```

One real row:

| Column | Value |
|---|---|
| `Id` | `Ranger1` |
| `ClassNo` | `1` |
| `Character` | `Metadata/Characters/Dex/DexFour` |
| `Name` | `Deadeye` |
| `FlavourText` | `A woman can change the world with a single well-placed arrow.` |
| `PassiveTreeImage` | `Art/2DArt/BaseClassIllustrations/DeadeyeAscendancy.dds` |
| `Disabled` | `False` |
| `BaseAscendancy` | `None` |

`Witch3b` (`Abyssal Lich`) is an alternate row: `BaseAscendancy=Lich`,
`ClassNo=6`. Its page is live and is included below.

### `Characters.dat`

**12 rows.** The linking fields are:

```
Id, Name, BaseClass, IntegerId, StartingPassive, PassiveTreeImage
```

One real row:

| Column | Value |
|---|---|
| `Id` | `Metadata/Characters/Str/StrFourb` |
| `Name` | `Warrior` |
| `BaseClass` | `Marauder` |
| `StartingPassive` | a `PassiveSkills` row, id `Marauder2` |
| `PassiveTreeImage` | `Art/2DArt/BaseClassIllustrations/WarriorAscendancy.dds` |

The table value is `BaseClass=Marauder`. The live page class is `Warrior`,
which is `Characters.Name`. The table does not explain why these differ.

### `PassiveSkills.dat`

**9,731 rows.** The ascendancy fields are:

```
Id, Name, Ascendancy, IsNotable, IsKeystone,
IsAscendancyStartingNode, Stats, Stat1Value..Stat7Value,
PassiveSkillGraphId, Requirement, UnlockedBy, VisibleForAscendancy
```

One real row:

| Column | Value |
|---|---|
| `Id` | `AscendancyRanger1Notable1` |
| `Name` | `Endless Munitions` |
| `Ascendancy` | `Ranger1` (`Deadeye`) |
| `IsNotable` | `True` |
| `IsAscendancyStartingNode` | `False` |
| `Stats` | `number_of_additional_projectiles` |
| `Stat1Value` | `1` |

The start node for Deadeye is
`AscendancyRanger1Start` (`Name=Deadeye`, `IsAscendancyStartingNode=True`).
Deadeye has **19** ascendancy passive rows; **8** are notables.

### Live page count

`Category:Ascendancy classes` reports **31 members**, but these are **23
pages plus 8 subcategories**:

| Class subcategory | Pages |
|---|---:|
| Druid ascendancy classes | 2 |
| Huntress ascendancy classes | 3 |
| Mercenary ascendancy classes | 3 |
| Monk ascendancy classes | 3 |
| Ranger ascendancy classes | 2 |
| Sorceress ascendancy classes | 3 |
| Warrior ascendancy classes | 3 |
| Witch ascendancy classes | 4 |
| **Total pages** | **23** |

The 23 pages are the current data-backed pages. `Ascendancy.dat` also has 14
rows with `[DNT-UNUSED]` names; they are not live classes. The live
`Ascendancy class` article also shows four unreleased pages (`Master-at-Arms`,
`Knight`, `Assassin`, `Infiltrator`) that have no row in this cache. Those
four are not part of the 23 current pages.

## 2. All 23 live ascendancy rows

`Ascendancy.Name` is the page title. `Ascendancy.Id` is the template `name`.
The counts use `PassiveSkills.Ascendancy`; the start node uses
`IsAscendancyStartingNode`.

| `Id` | Page | Class | Passive rows | Notables | Start node |
|---|---|---|---:|---:|---|
| `Warrior1` | Titan | Warrior | 17 | 8 | `AscendancyWarrior1Start` |
| `Warrior2` | Warbringer | Warrior | 19 | 9 | `AscendancyWarrior2Start` |
| `Warrior3` | Smith of Kitava | Warrior | 24 | 18 | `AscendancyWarrior3Start` |
| `Ranger1` | Deadeye | Ranger | 19 | 8 | `AscendancyRanger1Start` |
| `Ranger3` | Pathfinder | Ranger | 27 | 9 | `AscendancyRanger3Start` |
| `Huntress1` | Amazon | Huntress | 19 | 9 | `AscendancyHuntress1Start` |
| `Huntress2` | Spirit Walker | Huntress | 18 | 9 | `AscendancyHuntress2Start` |
| `Huntress3` | Ritualist | Huntress | 19 | 8 | `AscendancyHuntress3Start` |
| `Witch1` | Infernalist | Witch | 23 | 11 | `AscendancyWitch1Start__` |
| `Witch2` | Blood Mage | Witch | 19 | 9 | `AscendancyWitch2Start` |
| `Witch3` | Lich | Witch | 19 | 9 | `AscendancyWitch3Start_` |
| `Witch3b` | Abyssal Lich | Witch | 4 | 4 | none (alternate) |
| `Sorceress1` | Stormweaver | Sorceress | 21 | 10 | `AscendancySorceress1Start_` |
| `Sorceress2` | Chronomancer | Sorceress | 17 | 8 | `AscendancySorceress2Start` |
| `Sorceress3` | Disciple of Varashta | Sorceress | 25 | 18 | `AscendancySorceress3Start` |
| `Mercenary1` | Tactician | Mercenary | 21 | 10 | `AscendancyMercenary1Start` |
| `Mercenary2` | Witchhunter | Mercenary | 17 | 8 | `AscendancyMercenary2Start` |
| `Mercenary3` | Gemling Legionnaire | Mercenary | 20 | 8 | `AscendancyMercenary3Start` |
| `Druid1` | Oracle | Druid | 17 | 8 | `AscendancyDruid1Start` |
| `Druid2` | Shaman | Druid | 17 | 8 | `AscendancyDruid2Start` |
| `Monk1` | Martial Artist | Monk | 17 | 8 | `AscendancyMonk1Start` |
| `Monk2` | Invoker | Monk | 20 | 9 | `AscendancyMonk2Start` |
| `Monk3` | Acolyte of Chayula | Monk | 24 | 10 | `AscendancyMonk3Start` |

Every row has a `Name`, `Id`, `Character` and `FlavourText`. There are no
missing template fields in these 23 rows.

## 3. Live templates

The live pages are full articles. Their infobox is exactly this two-parameter
template. The parameter order is `name`, then `flavour_text`.

### Deadeye (Ranger)

```wikitext
{{Ascendancy class
|name = Ranger1
|flavour_text = ''A woman can change the world with a single well-placed arrow.''
}}
```

### Titan (Warrior)

```wikitext
{{Ascendancy class
|name = Warrior1
|flavour_text = ''Incredible might has always laid buried within you. Now is the time to rise.''
}}
```

Both pages then continue with manual content:

```
[[File:<Page> official art.jpg|thumb|right|...]]
'''<Page>''' is an [[Ascendancy class]] for the [[<Class>]].
==Overview==
...manual prose...
==Passive skills==
===Notable skills===
...manual table of {{psl}} rows and prerequisites...
===Minor skills===
{{Query ascendancy passive skills|ascendancy=0|where=...}}
==Version history==
...manual history...
{{Navbox Characters}}
```

`Template:Ascendancy class` calls
`{{#invoke:data tables|ascendancy_class}}`. The module parses
`name`, then `character`, `flavour_text`, `id` and `character_id`. Only
`name` and `flavour_text` are template inputs; the other three are derived
from `Module:Game` constants and stored in Cargo.

## 4. Which template fields have a source

| Template field | Data source | Result |
|---|---|---|
| page title | `Ascendancy.Name` | **23/23 resolve** |
| `name` | `Ascendancy.Id` | **23/23 resolve** |
| `flavour_text` | `Ascendancy.FlavourText`, wrapped in `''...''` | **23/23 resolve** |
| `character` (derived) | `Ascendancy.Character.Name`, reached by the `name` constant | **23/23 resolve** |
| `id` (derived) | `Module:Game` lookup of `name`; same value as `Ascendancy.Id` | **23/23 resolve** |
| `character_id` (derived) | `Module:Game` lookup of `name`; the value is compatible with `Characters.Id`, but the module is not a direct table link | **23/23 resolve** |
| overview prose | none | **missing** |
| official art file | none; `PassiveTreeImage` is a DDS, not the wiki `official art.jpg` | **missing** |
| version history | none | **missing** |
| passive table layout and prerequisites | `PassiveSkills` gives nodes, names, stats and the ascendancy link; the live table's manual row order, prerequisite/preceding columns and grouping are not a stored table | **partial/missing** |

The template itself is **fully sourceable**. A complete live page is not:
the section bodies are editor-written, not a table. A builder must not replace
a live page with only the infobox.

## 5. Dry run

Added the `ascendancy` handler at
[ascendancy.py](../PyPoE/cli/exporter/poe2wiki/parsers/ascendancy.py). It uses
the normal `poe2wiki` command surface and the normal dry-run path. Its
`WikiCondition` replaces only the first `{{Ascendancy class}}` template; it
keeps the existing article body. The handler therefore cannot replace a live
article with an infobox-only stub.

```bash
PYPOE2_DATA_DIR=.cache/pypoe2/0.5.5.10 \
  poetry run pypoe_exporter poe2wiki ascendancy name Deadeye Titan \
  -w --wiki-dry-run
# 2 ascendancy classes left for processing.
```

The all-rows dry run is:

```bash
PYPOE2_DATA_DIR=.cache/pypoe2/0.5.5.10 \
  poetry run pypoe_exporter poe2wiki ascendancy rowid 0 37 \
  -w --wiki-dry-run
# 23 ascendancy classes left for processing.
```

The run produced **23 infoboxes**. Every one has both fields. The two samples
match the live infobox byte for byte:

| Page | Generated template | Live template |
|---|---|---|
| Deadeye | `name=Ranger1`, exact flavour | exact match |
| Titan | `name=Warrior1`, exact flavour | exact match |

Generated Deadeye:

```wikitext
{{Ascendancy class
|name = Ranger1
|flavour_text = ''A woman can change the world with a single well-placed arrow.''
}}
```

Generated Titan:

```wikitext
{{Ascendancy class
|name = Warrior1
|flavour_text = ''Incredible might has always laid buried within you. Now is the time to rise.''
}}
```

The generated infobox is not a full article. The body remains the live body.
No page was created or edited on `poe2wiki.net`; the empty-namespace guard
was not changed.

## 6. Decision

The data fills the **ascendancy-class template**: page title, `name` and
`flavour_text` resolve for all 23 live pages. The data does **not** fill the
rest of the live page. The missing fields are the overview prose, the official
art file, the version history and the manually ordered passive table with
prerequisites.

The correct next step is to keep the infobox updater limited to the infobox,
or add a separate page-body source/editor workflow. Do not point it at new
pages yet. The 31-member category is not 31 data rows: it is 23 pages plus
8 class subcategories. The literal 31-page request cannot be built from the
cache because the 8 extra members are subcategories and 4 other live links
are unreleased rows with no cache data.
