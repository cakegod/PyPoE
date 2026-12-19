# PoE2Wiki comparison warnings — 17 December 2026

**Historical data note.** The English build `1.0.0.4.3`, downloaded snapshot and
confirmed-edit database used for this report are not retained in this checkout.
The counts below are observations from that run and cannot be reproduced here.

**4,488 warning rows, not 4,488 broken pages.** Two thirds (2,943) mention a
passive missing from the available client graphs. The strongest connection
between topics is that all 68 base-item conflicts involve missing modifiers.

## Scope and counting

English PoE 2 build `1.0.0.4.3`, PyPoE `c1b0f61b`, downloaded snapshot
`20261217T202845246423Z-fc2c4764` (42,186 pages, 20:28–20:33 UTC). Each
Compare pages topic ran separately with `--offline --wiki-snapshot …/pages.jsonl.gz
--create`, local game data and an isolated reports directory. Item comparison
used a copy of the existing confirmed-edit database; without it the same
conflicts need not appear. No site requests, edits or uploads.

Counts are warning records in `todos.jsonl`, as used by the preview UI, not
unique titles, audit issues, or proposed changes. A client record can be held
before any page lookup. Seven topics with previous snapshot previews produced
byte-identical warning files: passives, gems, items, implicit modifiers,
modifiers, areas and ascendancies. Lua and game tables were also run offline.

| Compare pages topic | Warnings | Main finding |
|---|---:|---|
| Passive skills | 3,344 | 2,943 absent from graphs, including 2,760 with matching wiki IDs |
| Gems | 526 | 523 gem records and 3 site dependencies |
| Base items | 497 | 429 reviews and 68 confirmed-edit conflicts |
| Missing item modifiers | 0 | 171 present and 46 missing; missing pages are proposals |
| Modifiers | 38 | Existing stat text would be lost |
| Areas | 13 | Eight excluded records, five incomplete or conflicting drafts |
| Ascendancies | 4 | All four infoboxes are commented out |
| Lua modules | 45 | 39 pack issues, one keyword issue and five manual merges |
| Game tables | 21 | 18 table index warnings and three site dependencies |

## Findings and recommended checks

### Passive skills

Counted the graph phrase anywhere in the reason, not just the 2,654 rows
where it stands alone. Of 2,943 affected records, 2,760 have the same title
and `id` in the snapshot; 183 have no exact-title hit. Of the matches, 427
still contain connection fields. Check those against tree versions and
variants first. For example, `Passive Skill:Attributes87` has a name, icon
and stat text even though the graph check fails. The exporter checks known
replacements as well as direct graph membership. Absence does not prove a
page is obsolete. Do not delete these pages on this evidence.

Of the other 401 rows, 180 lack an ID or name and 70 report only a missing
icon. The rest include hidden neighbours, missing translations or descriptions,
and stat values without IDs. Separate these client checks from page conflicts.

### Gems

355 of 523 gem rows mention translation problems: 188 assumed zero only,
93 missing translation only, 74 both (counting just these two flags). For
example, Ice Nova lacks a translation for `base_skill_effect_duration`;
Leap Slam assumes missing attack-speed inputs are zero. Check conditional
and display-only inputs before trusting generated text. Another 100 rows
protect historical, unavailable or unreleased records. The remaining 68
include 35 duplicate ID/title targets, 14 without a single top-level Item
and nine variant mismatches. Some titles, such as Daze and Invocation,
are keyword articles, not broken gem infoboxes.

The three separate site warnings concern `Template:Item/gem-sections.css`
(missing), `Module:Skill` (upgrade) and `Module:Item` (site edits). Preserve
local changes when reviewing reader support.

### Base items and missing item modifiers

* **68 conflicts:** the saved wiki value differs from both the last confirmed
  value and the proposal. Each has at least one disputed implicit referring to
  a missing modifier. Across all slots that accounts for 41 of 46 missing IDs.
  Of 63 `implicit1` conflicts, 62 are blank on the wiki; Toxic Quiver has a
  different value. The other five conflicts involve later slots. Only 22
  conflicts are implicit-only. For example, Spiked Club also has maximum
  physical damage 24 on the wiki versus 25 in the export. Review modifiers
  first, then reconcile edits; creating pages alone cannot clear conflicts.
* **69 identity/class warnings:** the client export and snapshot agree on
  metadata ID for 68. Of these, 59 wiki `Shield` records split into 22
  `TowerShield`, 19 `Targe` and 18 `CrestShield` in the client. Verify class
  support before migration. Other changes are five QuestItem → InstanceLocalItem,
  two MapFragment → AtlasCurrency, one QuestItem → StackableCurrency and Temple
  Spear (wiki `Warstaff`, client `Spear`, wiki tags already say spear).
  Liquid Verisium is the actual ID discrepancy: `CurrencyVerisiumMetalReroll`
  versus `CurrencyRerollRemnant`. Check identity rather than renaming blindly.
* **Other reviews:** 222 historical/unavailable/unreleased, 32 shared names,
  26 protected text differences (25 liquid emotions and Bloodvial of Sevira),
  34 missing related records and 46 other checks. These include 12 belts
  without explicit charm-slot evidence and four Shrine Sceptre variants with
  drop level 24 on the wiki versus 26 in game data. Diluted Liquid Ire would
  lose the word “Prefix” from outcome labels; keep editorial detail.
* **Missing item modifiers:** 46 create proposals, not warnings. This scope
  checks only referenced modifiers and overlaps the full modifier comparison.
  Offline checks do not establish the state of the site's Cargo index.

### Modifiers

All 38 have `stat_text` in the snapshot and no generated replacement. 27
mention traps, e.g. `JewelTrapThrowSpeed` has `(4-8)% increased Trap Throwing
Speed`. Check translation coverage and whether these stats are still displayed
before changing text. The 17 internal records are not warning rows.

### Areas

Seven disabled or unverified records: `G1_10`, `G2_3s`, `G2_8a`, `G2_11`,
`G3_15`, `G4_9_`, `G4_14`. `Conquerors_Village_Defence2` lacks an ID or name.
`G2_town` omits `G2_11`; `G4_town` omits `G4_6`, `G4_9_` and `G4_14`.
`MapChateau` and `MapSuburb` have unfinished flavour text; `G_Endgame_Town`
has conflicting sources. Preserve existing links and prose pending verification.

### Ascendancies

Master-at-Arms, Knight, Assassin and Infiltrator all have an `Ascendancy class`
inside an HTML comment with a blank name. The parser correctly sees no active
infobox. Confirm intent and fill in the name before enabling it. The other
23 have update proposals.

### Lua modules

31 missing monster references and eight mismatched additional counts affect
18 pack keys. Do not pair unequal lists by position. `IceFragment` lacks a
matching keyword ID. Five existing modules need maintainer review: character
stats, monster stats, keywords, keywords lookup and gem tags. The 45 rows
represent 24 distinct titles or keys, not 45 Lua pages.

### Game tables

Verified 5,402 row numbers under 1,266 unindexed keys across 18 of 1,409
tables in `tables.json`. `MiscAnimatedArtVariations` accounts for 3,319 rows.
For example, `HeistDoors` uses `CounterThaumaturgeDoorIn` for rows 9 and 10.
Use row numbers, not an arbitrary first match. `Module:PyPoE`, `Template:Game
data` and `Template:Game data/styles.css` are missing. The 2,131 proposed
creations are separate from these warnings.

## Other offline checks (not part of Compare pages totals)

* **Unique items:** 505 reviews, one missing (Vow of Naoma), eight matches.
  496 reviews are differences from the bundled, unversioned PoE2DB reference,
  not proof the snapshot is wrong. The rest include ambiguous parameters,
  template mismatches and two reference caveats.
* **Maintenance:** 318 markers on 271 titles, including 222 plain stub markers.
  Another 539 monster pages have no matching export in this run; PoE 2 has no
  dedicated monster comparison. This does not establish that they are obsolete.
* **Artwork:** standalone comparison requires live access and a selection.
  Not run live. The downloaded audit lists 907 Wantedfiles entries, not a
  verified list of missing game PNGs.

## Follow-up verification (70ecca23 and fa3ce075)

The counts above are the original baseline. Repeating the item comparison on
that same download with the same confirmed-edit history yielded **438 item
warnings** (370 reviews, 68 conflicts), down from 497. This gives **4,429
remaining warnings** across the original topics. No wiki pages were edited.

* The wiki's `Module:Game` defines `Shield`, not the three client subclasses.
  Matching those subclasses still requires identical metadata ID and rarity.
  All 40 proposed updates preserve `Shield` and match the client implicit.
  They depend on missing `ShieldImplicitDisplayRaiseShield1` (28 pages) and
  `BucklerImplicitDisplayParry1` (12). They are not finished wiki repairs.
  Of the other 19, 18 are historical and Stratified Targe needs evasion review.
* Every populated `LiquidEmotionOutcomes` slot agrees with the linked mod's
  generation type. The renderer now uses localized affix labels. Twenty old
  differences match exactly; Potent Liquid Ferocity now correctly flags the
  absence of those labels. Six emotion descriptions still need review, e.g.
  Ancient Liquid Despair has all three affix types reversed on the wiki.
* The 68 item conflicts are unchanged. Reclassifying unplaced passives and
  accepting unverified manual modifier text were both reverted. Passive and
  modifier warning files and edit plans match the baseline byte for byte.

## Offline repair rehearsal (0af23bf3 and 613cc70f)

**Unmodified download:** 4,428 remaining warnings (525 gems including site
checks, 438 items, other counts as above). The child stat dictionary now
renders inherited durations: Molten Crash fissure 8 s, Vine Arrow plant 12 s,
Storm Lance lodged spear 6 s (charged variant retains 1.5 s), Fangs of Agnar
ice crystal 5 s. These four still require review for other reasons. Ice Nova's
Cold-Infused section already renders the exact inherited 8 s; checking the
actual rendered numeric slot now verifies it and yields an update proposal.
The standalone modifier range fix also corrects the Alloy Crossbow draft
from 15–10% to 10–15%. No proposal was published.

**Simulation only:** `releases/offline-audit-20261217/rehearsal/` contains
`changes.jsonl` (before/after text, not an upload plan), `validation.csv`,
`pending.jsonl`, `ice-nova.jsonl`, `modifier-drafts.jsonl` and the separate
`original-snapshot-warnings.csv`. Never use the simulation's synthetic page
IDs or revisions for publishing. All 46 new modifiers compared current and
all 217 dependencies were found. Of 115 staged item edits, 84 compared
current, 29 still need other changes (tags or inherent skills), and two
conflicted. Item warnings in this rehearsal: 363 reviews and two conflicts.
The two robe metadata IDs now map to each other's previously confirmed pages;
verify the move history for Arcane Raiment and Enlightened Robe before any
change. The synthetic snapshot is not a complete namespace audit, so its
missing-page checks cannot replace those on the original download.
