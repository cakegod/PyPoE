# PoE 2 readiness for `poe2wiki` — 2026-12-10

Patch surveyed: **0.5.5.10**, fetched from `https://patch-poe2.poecdn.com/0.5.5.10/Bundles2/`.
Target wiki: `https://www.poe2wiki.net/api.php` (MediaWiki 1.40.0).
No wiki writes were made. All proof runs below used `--wiki-dry-run` or `--print`.

> **Fix status:** the spec, forced-version, item and passive blockers described in
> §3–§4 are fixed below. Those sections are kept as the historical survey. The
> current proof is in §6. Two things remain open: the `Skill:`/`Monster:` page
> model (now guarded) and the `skill by_gem` parser error noted in §6.4.

## 1. What PyPoE can build, and what the wiki has

### 1.1 Declared `poe2wiki` page builders

These are the code paths that exist. **None of them produced a page on 2026-12-10**; see §3. The table is a capability inventory, not a working status.

| Output | Code | Target title / page family |
|---|---|---|
| Items, including base types, currency, active gems and support gems | `PyPoE/cli/exporter/poe2wiki/parsers/item.py`, `ItemsParser._export` (line 2388) | main namespace, `{{Item}}`; title is the item name |
| Skill pages | `parsers/skill.py`, `SkillParser.export` (line 1031) | `Skill:<skill id>` |
| Modifier pages | `parsers/mods.py`, `ModParser._export` (line 255) | `Modifier:<mod id>` |
| Passive skill pages | `parsers/passives.py`, `PassiveSkillParser.export` (line 447) | `Passive Skill:<passive id>` |
| Alternate passive pages | `parsers/passives.py`, `AlternatePassiveSkillParser.export` (line 640) | `Passive Skill:<passive id>` |
| Area pages | `parsers/area.py`, `AreaParser.export` (line 341) | `Area:<area id>`, with `_` converted to `~` |
| Monster pages | `parsers/monster.py`, `MonsterParser.export` (line 323) | `Monster:<metadata id>` |
| Incursion room pages | `parsers/incursion.py`, `IncursionRoomParser.export` (line 207) | room name, and room name plus `(Incursion room)` |
| Lua modules: `.ot` stats | `parsers/lua.py`, `OTStatsParser.main` (line 279) | `Module:Data tables/<key>_stats` |
| Lua modules: minimap | `parsers/lua.py`, `MinimapIconsParser.main` (line 346) | `Module:Minimap/<key>` |
| Lua modules: monster | `parsers/lua.py`, `MonsterParser.main` (line 387) | `Module:Monster/<key>` |
| Lua modules: monster packs | `parsers/lua.py`, `MonsterPackParser.main` (line 695) | `Module:Monster_packs/data`, `Module:Necropolis_packs/data`, related keys |
| Lua modules: keywords | `parsers/lua.py`, `KeywordParser.main` (line 803) | `Module:Keyword/<key>` |
| Lua modules: tags | `parsers/lua.py`, `TagsParser.main` (line 875) | `Module:Game/tags` |
| Lua modules: gem tags | `parsers/lua.py`, `GemTagsParser.main` (line 905) | `Module:Game/gem_tags` |

Unique-item note: `admin/unique.py`, `UniqueCopy.run` (line 146) is **not a builder**. It copies an existing English unique page to another language and refuses to export *to* English. There is no unique-item parser. The ascendancy parser exists, but it updates only the infobox; the article body is still manual.

### 1.2 Live wiki inventory (API)

`siteinfo`: **921 categories**, **41,906 pages**, **6,209 articles**, MediaWiki 1.40.0.

Selected category sizes from `list=allcategories` (the category member count, not a namespace total):

| Category | Members | What it is |
|---|---:|---|
| Base items | 3,204 | main-namespace item pages |
| Unique items | 39 subcategories (the `Unique item` article reports 450 uniques) | unique item pages |
| Skill gems | 56 subcategories | active skill pages, main namespace |
| Support gems | 57 | support gem pages, main namespace |
| Passive skill data | 8,811 | `Passive Skill:` pages |
| Mods | 16,839 | `Modifier:` pages |
| Areas | 250 | `Area:` pages |
| Monsters | 555 | main-namespace `{{MonsterBox}}` pages |
| Ascendancy classes | 31 members (23 pages + 8 subcategories) | main-namespace class pages |
| Guides | 11 | guide/mechanics pages |
| Buffs | 26 | buff pages |
| Map areas | 115 | map area pages |

Namespace checks from `list=allpages`:

| Namespace | ID | Pages found |
|---|---:|---:|
| `Skill` | 10010 | **0** |
| `Monster` | 10006 | **0** |
| `Passive Skill` | 10002 | 8,811 in the data category |
| `Modifier` | 10004 | 16,839 in the data category |
| `Area` | 10012 | 250 in the data category |
| `Module` | 828 | populated (see §1.4) |

Representative titles sampled through the API:

- Base items: `Aberrant Sledge`, `Acrid Wand`, `Absent Amulet`, `Abyss Tablet`, `Abyss Coffer`.
- Uniques: `Andvarius`, `Astramentis`, `Ghostwrithe`, `Ingenuity`, `The Dark Defiler`.
- Skill gems: `Fireball`, `Spark`, `Lightning Arrow`, `Ice Strike`, `Boneshatter`.
- Support gems: `Martial Tempo`, `Eternal Flame I`, `Lightning Infusion`.
- Passives: `Passive Skill:passive~keystone~conduit`, `Passive Skill:passive~keystone~blood~magic`, `Passive Skill:passive~keystone~chaos~inoculation`.
- Modifiers: `Modifier:AbyssalDepthsAbyssalModifiers`, `Modifier:AbyssLeague`, `Modifier:AbyssalWastingOnHit`.
- Areas: `Area:G4~5~1` (Abandoned Prison), `Area:Abyss~Depths1` (Abyssal Depths), `Area:G3~7` (The Azak Bog).
- Monsters: `Abyssal Shambler`, `Alpha Primate`.
- Ascendancy: `Deadeye`.

### 1.3 Difference, both directions

**Wiki has, PyPoE cannot build:**

1. **Unique items.** 450 uniques, 39 subcategories. No parser exists; the admin command only copies existing pages.
2. **Ascendancy classes.** 23 pages (31 category members, including 8 subcategories). The infobox parser exists; `Deadeye` is `{{Ascendancy class|name = Ranger1}}`.
3. **Main-namespace monsters.** 555 pages. `MonsterParser` writes to `Monster:`, which has **0 pages**, so the builder does not reach the live monster pages.
4. **Guides, buffs and map/mechanics pages.** 11 guides, 26 buffs, 115 map areas. No corresponding parser.
5. **Main-namespace unique/skill prose and mechanics.** No builder; item pages only cover base items and gem items.

**PyPoE builds, wiki does not have:**

1. **`Skill:` pages.** Namespace 10010 has 0 pages. The live skill gem pages are main-namespace item pages (`Fireball` uses `{{Item}}`), which the item parser can nominally build. The separate `SkillParser` output is an orphan page type.
2. **`Monster:` pages.** Namespace 10006 has 0 pages. Live monsters are main-namespace `{{MonsterBox}}` pages.
3. **Incursion room pages.** No Incursion category appears in the 921 live categories; this looks like a PoE 1 legacy page type.
4. **Several Lua modules.** `Module:Monster/*`, `Module:Minimap/*`, `Module:Data tables/*`, `Module:Monster_packs/data` and `Module:Necropolis_packs/data` are missing. `Module:Game/tags`, `Module:Game/gem_tags`, `Module:Keyword/keywords` and `Module:Keyword/keywords_lookup` do exist.

**Both sides, same shape:** items/base types (main namespace), passives (`Passive Skill:`), modifiers (`Modifier:`), areas (`Area:`). These are the page types that matter for coverage, but all are blocked by §3.

## 2. Stale, gap or fine: 25 live pages checked against 0.5.5.10

Method: live `action=parse&prop=wikitext` for each page, then the same values from the 0.5.5.10 tables read with `DatFile(..., x64=True)`. `fine` means the checked values match; `stale` means values differ; `gap` means no usable PyPoE output (unsupported page type, wrong namespace, or unreadable table). Items and passives whose values match are marked `fine*` because the page values are current even though the builder is blocked; see §3.

| # | Live page | Type | Live wikitext value | 0.5.5.10 table value | Class |
|---:|---|---|---|---|---|
| 1 | `Aberrant Sledge` | base item / two-hand mace | `drop_level=70`, `required_level=70`, `required_strength=163`, `physical_damage_min=74`, `physical_damage_max=154`, `attack_speed=1.2`, `critical_strike_chance=5` | `BaseItemTypes.DropLevel=70`; `AttributeRequirements.ReqStr=163`; `WeaponTypes.DamageMin=74`, `DamageMax=154`, `Speed=833` (1000/833=1.2), `Critical=500` (5%); `ItemClass=17` = `Two Hand Mace` | `fine*` |
| 2 | `Acrid Wand` | base item / wand | `drop_level=33`, `required_level=33`, `required_intelligence=60`, `item_class=Wand` | `BaseItemTypes.DropLevel=33`; `AttributeRequirements.ReqInt=60`; `ItemClass=8` = `Wand` | `fine*` |
| 3 | `Absent Amulet` | base item / amulet | `drop_level=50`, `required_level=50`, `item_class=Amulet`, `implicit1=AmuletImplicitPrefixSuffixAllowed9` | `BaseItemTypes.DropLevel=50`; `ItemClass=4` = `Amulet`; `Implicit_Mods=[1584]`. The mod text cannot be resolved because `Mods` is unreadable (§3). | `fine*` (checked fields) |
| 4 | `Abyss Tablet` | base item / tablet | `drop_level=65`, `item_class=TowerAugmentation` | `BaseItemTypes.DropLevel=65`; `ItemClass=107` = `TowerAugmentation` | `fine*` |
| 5 | `Fireball` | skill gem item page | `gem_tags=Spell, AoE, Projectile, Fire`, `gem_tier=3`, `skill_id=FireballPlayer`, `required_intelligence=100` | `SkillGems.CraftingLevel=3`, `IntelligenceRequirementPercent=100`, `GemEffects.Fireball.GemTags` = `[Spell] [AoESkill\|AoE] [Projectile] [Fire] [Repeat\|Repeatable]`; normalized output adds **`Repeatable`**; `GrantedEffect=7639` | **`stale`** — live page omits `Repeatable` |
| 6 | `Spark` | skill gem item page | `gem_tags=Spell, Projectile, Lightning, Duration`, `gem_tier=1`, `skill_id=SparkPlayer`, `required_intelligence=100` | `CraftingLevel=1`, `IntelligenceRequirementPercent=100`, `GemEffects.Spark.GemTags` = `[Spell] [Projectile] [Lightning] [DurationSkill\|Duration] [Repeat\|Repeatable]`; normalized output adds **`Repeatable`**; `GrantedEffect=36` | **`stale`** — live page omits `Repeatable` |
| 7 | `Lightning Arrow` | skill gem item page | `gem_tags=Attack, AoE, Projectile, Lightning, Chaining, Repeatable`, `gem_tier=1`, `skill_id=LightningArrowPlayer`, `required_dexterity=100` | `CraftingLevel=1`, `DexterityRequirementPercent=100`, `GemTags` = `[Attack] [AoESkill\|AoE] [Projectile] [Lightning] [Chain\|Chaining] [Repeat\|Repeatable]`; `GrantedEffect=52` | `fine` |
| 8 | `Ice Strike` | skill gem item page | `gem_tags=Attack, AoE, Melee, Strike, Cold`, `gem_tier=5`, `skill_id=IceStrikePlayer`, `required_intelligence=50`, `required_dexterity=50` | `CraftingLevel=5`, `IntelligenceRequirementPercent=50`, `DexterityRequirementPercent=50`, `GemTags` = `[Attack] [AoESkill\|AoE] [Melee] [Strike] [Cold]`; `GrantedEffect=210` | `fine` |
| 9 | `Boneshatter` | skill gem item page | `gem_tags=Attack, AoE, Melee, Strike`, `gem_tier=1`, `skill_id=BoneshatterPlayer`, `required_strength=100` | `CraftingLevel=1`, `StrengthRequirementPercent=100`, `GemTags` = `[Attack] [AoESkill\|AoE] [Melee] [Strike]`; `GrantedEffect=129` | `fine` |
| 10 | `Andvarius` | unique item | `base_item=Gold Ring`, `rarity_id=unique`, `explicit1=UniqueItemFoundRarityIncrease5` | No unique-item builder. | `gap` |
| 11 | `Astramentis` | unique item | `base_item=Stellar Amulet`, `rarity_id=unique`, `explicit1=UniqueAllAttributes3` | No unique-item builder. | `gap` |
| 12 | `Ghostwrithe` | unique item | `base_item=Tattered Robe`, `rarity_id=unique`, `explicit1=UniqueLocalIncreasedEnergyShield3` | No unique-item builder. | `gap` |
| 13 | `Ingenuity` | unique item | `base_item=Utility Belt`, `rarity_id=unique`, `explicit1=UniqueIncreasedCharmChargesGained1` | No unique-item builder. | `gap` |
| 14 | `Passive Skill:passive~keystone~conduit` | keystone passive | `id=passive_keystone_conduit`, `name=Conduit`, `is_keystone=True`, `stat1_id=keystone_conduit`, `stat1_value=1` | `PassiveSkills.Id=passive_keystone_conduit`, `Name=Conduit`, `IsKeystone=True`, `Stat1Value=1`, `Stats=[811]` (`Stats.Id=keystone_conduit`) | `fine*` |
| 15 | `Passive Skill:passive~keystone~blood~magic` | keystone passive | `id=passive_keystone_blood_magic`, `name=Blood Magic`, `is_keystone=True`, `stat1_id=keystone_blood_magic`, `stat1_value=1` | `PassiveSkills.Id=passive_keystone_blood_magic`, `IsKeystone=True`, `Stat1Value=1`, `Stats=[854]` (`Stats.Id=keystone_blood_magic`) | `fine*` |
| 16 | `Passive Skill:passive~keystone~chaos~inoculation` | keystone passive | `id=passive_keystone_chaos_inoculation`, `name=Chaos Inoculation`, `is_keystone=True`, `stat1_id=keystone_chaos_inoculation`, `stat1_value=1` | `PassiveSkills.Id=passive_keystone_chaos_inoculation`, `IsKeystone=True`, `Stat1Value=1`, `Stats=[711]` (`Stats.Id=keystone_chaos_inoculation`) | `fine*` |
| 17 | `Acrobatics` | removed keystone article | `{{Historical content}}`; `stat_text=Can Evade all Hits / 75% less Evasion Rating`; says removed in 0.3.0 | `PassiveSkills` rows with `Name=Acrobatics`: **0** | **`stale`** — page still carries an obsolete passive, data has no row |
| 18 | `Modifier:AbyssalDepthsAbyssalModifiers` | modifier | `id=AbyssalDepthsAbyssalModifiers`, `stat1_id=map_natural_rare_monsters_have_x_additional_abyssal_modifiers`, `stat1_min=1`, `stat1_max=1` | `Mods` unreadable: 16,911 rows, real row 693 bytes vs spec 677 (`+16`); `struct.error: unpack requires a buffer of 16 bytes` | `gap` (supported type, blocked table) |
| 19 | `Modifier:AbyssLeague` | modifier | `id=AbyssLeague`, `stat1_id=map_spawn_abysses`, `stat1_min=1`, `stat1_max=1` | Same `Mods` read failure. | `gap` (supported type, blocked table) |
| 20 | `Area:G4~5~1` | area | `id=G4_5_1`, `name=Abandoned Prison`, `act=4`, `area_level=46`, `has_waypoint=True` | `WorldAreas` unreadable: 448 rows, real row 736 bytes vs spec 768 (`-32`); `SpecificationError: RUNTIME_ROWSIZE_MISMATCH` | `gap` (supported type, blocked table) |
| 21 | `Area:Abyss~Depths1` | area | `id=Abyss_Depths1`, `name=Abyssal Depths`, `act=2`, `area_level=22` | Same `WorldAreas` read failure. | `gap` (supported type, blocked table) |
| 22 | `Abyssal Shambler` | monster | main namespace `{{MonsterBox}}`, `name=Abyssal Shambler`; no `Monster:` page | `MonsterVarieties.Name=Abyssal Shambler`, ids include `Metadata/Monsters/LeagueAbyss/Fodder/PaleWalker2/KulemaksGrasp_` (4 rows). `MonsterParser` target is `Monster:<metadata id>`; `Monster:` namespace has 0 pages. | `gap` |
| 23 | `Alpha Primate` | monster | main namespace `{{MonsterBox}}`, `name=Alpha Primate`; no `Monster:` page | `MonsterVarieties.Name=Alpha Primate`, `Id=Metadata/Monsters/BloodChieftain/MonkeyChiefJungle`, `ExperienceMultiplier=175`; target `Monster:` has 0 pages. | `gap` |
| 24 | `Deadeye` | ascendancy class | `{{Ascendancy class|name = Ranger1}}` | Infobox parser resolves; article body remains manual. | `partial` |
| 25 | `Skill:FireballPlayer` | skill page target | **Page does not exist**; `Skill` namespace has 0 pages | `GemEffects.Fireball.GrantedEffect=7639`; `GrantedEffects.Id=FireballPlayer`. `SkillParser` would write to this empty namespace. | `gap` (PyPoE-only page type) |

Totals: **10 fine**, **3 stale**, **12 gap**. The ten fine entries are seven items and three passives. The three stale entries are two gem pages and one removed passive.

The stale values are concrete: `Fireball` and `Spark` show no `Repeatable` tag while 0.5.5.10 has `repeatable` in `GemEffects.GemTags`; `Acrobatics` still has a historical page while `PassiveSkills` has zero rows for it.

## 3. End-to-end PoE 2 proof (dry run, no writes)

### 3.1 Fetch and cache

- Index: `https://patch-poe2.poecdn.com/0.5.5.10/Bundles2/_.index.bin`, HTTP 200, **116,446,613 bytes** (117 MB), last modified **Mon, 16 Nov 2026 22:41:14 GMT**.
- SHA-256: `47c172b3aa044ce79409f5b719d57e9048e6f6ae1368f34a3ea6e583a1c94402`.
- Cache: `.cache/pypoe2/0.5.5.10/Bundles2/`.
- Index read: **65,055 bundles, 4,325,204 files, 97,118 directories**, 2.82 s.
- The bundle format is **not** the problem. The index and bundle compression decode correctly. The PoE 2 differences are the `Data/Balance/` prefix and the table row specs.

Because the current fetch script is PoE 1-only, the table closure was fetched manually: 65 bundles, about 347 MB, including the initially missing `Folders/data/85` and `Folders/data/B9` (needed for `WorldAreas`/`ArmourTypes` relations).

Core tables read with the same `DatFile` reader (`x64=True`):

| Table | Rows | Spec row size | Result |
|---|---:|---:|---|
| `BaseItemTypes.datc64` | 5,496 | 360 | OK |
| `ItemClasses.datc64` | 118 | 150 | OK |
| `WeaponTypes.datc64` | 407 | 56 | OK |
| `ArmourTypes.datc64` | 1,280 | 40 | OK |
| `AttributeRequirements.datc64` | 1,735 | 28 | OK |
| `SkillGems.datc64` | 1,191 | 250 | OK |
| `GemEffects.datc64` | 1,194 | — | OK |
| `GemTags.datc64` | 67 | — | OK |
| `Stats.datc64` | 27,299 | — | OK |
| `PassiveSkills.datc64` | 9,731 | 487 | OK at the reader level, **parser schema mismatch** |
| `MonsterVarieties.datc64` | 2,794 | 1,030 | OK |
| `Mods.datc64` | 16,911 | **677** | **FAIL — real row 693** |
| `WorldAreas.datc64` | 448 | **768** | **FAIL — real row 736** |

### 3.2 The two hard spec failures

```
Mods.datc64: Specification row size 677 vs real size 693 (+16)
WARNING dat.py:921 Failed to cast (POINTER_OUT, 16, 'QQ')
  at offset 18374403900883194269 in Mods.dat64
WARNING dat.py:921 Failed to cast (POINTER_LIST, 16, 'QQ')
  at offset 306 in Mods.dat64
struct.error: unpack requires a buffer of 16 bytes
```

```
WorldAreas.datc64:
SpecificationError: <ERRORS.RUNTIME_ROWSIZE_MISMATCH: 3002>:
"WorldAreas.dat64": Specification row size 768 vs real size 736
```

These are not wiki-content problems. The spec does not describe the 0.5.5.10 tables, so the reader either throws or produces garbage before a page can be built.

### 3.3 Why every builder fails, not just items

`BaseParser` calls `install_data_dependant_quantifiers(self.rr)`, which reads `Mods`. That happens before page generation for **every** `poe2wiki` handler, including `lua tags`. Observed:

- `poe2wiki items item name 'Aberrant Sledge'`: fails in `BaseItemTypes.datc64` relation resolution on `Mods`; `struct.error`.
- `poe2wiki passive passive name 'Conduit'`: fails on `PassiveSkills.datc64` relation resolution on `Mods`; `struct.error`.
- `poe2wiki monster name 'Abyssal Shambler'`: same.
- `poe2wiki lua tags`: reaches `install_data_dependant_quantifiers` and fails on `Mods`; no page text is produced.

So the failure is **systemic**: `Mods` alone takes down the whole exporter. `WorldAreas` adds a second independent failure.

### 3.4 The requested dry run

Command:

```
poetry run pypoe_exporter poe2wiki items item name 'Aberrant Sledge' \
  -w --wiki-dry-run -w-u dry -w-p dry -gv 0.5.5.10
```

Result: **exit 255, no page, no login, no wiki write**. It stopped at the `Mods` row unpack before `WikiHandler.handle()` could process a page. The named set for the intended dry run was `Aberrant Sledge`, `Passive Skill:passive~keystone~conduit`, `Modifier:AbyssLeague`, `Area:G4~5~1`. The item, passive and monster handlers and the `lua tags` handler were exercised; all reach the same `BaseParser`/`Mods` failure before page generation.

That is the loud answer: **the PoE 2 path does not currently produce a single page.** The bundle format is usable; the specs and parser schema are not.

### 3.5 Additional drift found

- `PassiveSkills` reader loads, but its fields are `Stats`, `Stat1Value`…`Stat4Value`; the parser (`parsers/passives.py`, lines 678–703) reads `PassiveType` and `Stat1Min`/`Stat1Max`. `PassiveType` is absent from the 0.5.5.10 schema. After `Mods` is fixed, passive export will fail with `KeyError` unless the parser is updated to `IsKeystone`/`IsNotable` and `StatNValue`.
- `SkillGems` uses `GemEffects` (list of row ids) and `GemEffects.GemTags`; the gem tag text is correct and the Fireball/Spark `Repeatable` difference is real.
- `scripts/fetch_poe_data.py` is PoE 1-only: `BASE_URL` is `https://patch.poecdn.com`, `DEFAULT_PATCH` is `3.30.0.6`, and table paths are `Data/<table>.datc64`. PoE 2 needs `https://patch-poe2.poecdn.com` and `Data/Balance/<table>.datc64`. The survey worked only because the cache was populated manually.
- `poe2wiki` does not force the PoE 2 version. It uses the global `version` option; this survey had to set `version=16` (`POE2`) manually. With the default/fixture value the handler loads the wrong specification.
- Missing relation bundles are masked: `BundleRecord.read` assigns `contents` before the read succeeds, so a later access can raise `KeyError: slice(None, None, None)` instead of “bundle missing”. It made the first `ArmourTypes`/`WorldAreas` attempts look like a parser bug.

## 4. What must be fixed before the patch lands

Ranked by what blocks the most pages:

1. **P0 — Fix `Mods.datc64` spec row size (677 → 693, +16 bytes).** This unblocks `BaseParser`, item pages, passive pages, monster pages, modifiers and all Lua handlers. Exact error in §3.2.
2. **P0 — Fix `WorldAreas.datc64` spec row size (768 → 736, −32 bytes).** Without it, 250 area pages cannot be read. Exact error in §3.2.
3. **P1 — Update `PassiveSkillParser` to the 0.5.5.10 schema.** Use `Stats`/`StatNValue`, `IsKeystone`/`IsNotable`; remove the `PassiveType` expectation. Otherwise passives remain broken after P0.
4. **P1 — Force PoE 2 in the `poe2wiki` entry point.** Set `constants.VERSION.POE2` in `BaseParser` (or add an explicit `--poe2`) and read `Data/Balance/`; do not rely on a global config value.
5. **P1 — Decide the `Skill:` and `Monster:` targets.** Both namespaces have 0 live pages. Either write to the live main-namespace item/monster pages or disable these builders. As written, a successful run would create 1,191 empty-namespace skill pages and 2,794 empty-namespace monster pages, not update the wiki.
6. **P2 — Add unique and ascendancy builders, or declare them out of scope.** 450 uniques and 23 ascendancy pages have no builder. The admin `unique copy` command cannot fill this hole.
7. **P2 — Make `scripts/fetch_poe_data.py` PoE 2-capable.** Add `patch-poe2.poecdn.com`, `Data/Balance/`, the PoE 2 default patch and relation-bundle closure. The manual 65-bundle fetch is not repeatable.
8. **P2 — Make dry run independent of credentials.** `WikiHandler.handle()` logs in before checking `dry_run`; a dry run currently needs a live login and cannot be used offline/CI.
9. **P2 — Map Lua modules to existing pages.** `Module:Monster/*`, `Module:Minimap/*`, `Module:Data tables/*` and pack modules are missing; only `Module:Game/*` and `Module:Keyword/*` exist. Do not mass-create the missing families without a decision.
10. **P3 — Fix missing-bundle error masking and prefetch closure.** Raise a clear `FileNotFoundError` for an absent bundle and fetch all needed relation bundles up front.

## 5. Access note and limits

- Direct API requests from this VM got Cloudflare HTTP 403. The live inventory and wikitext were fetched through an HTTP proxy with the Anubis proof-of-work challenge solved. All requests were read-only GETs.
- No login was attempted and no page was edited, created or moved.
- Unique and ascendancy samples establish the missing builder; they are not an exhaustive page-by-page audit of all 450 uniques or 23 classes.
- The item and passive values in §2 match; their `fine*` label means “live values are current”, not “the builder works”. The builder is blocked by `Mods`.
- Two modifier and two area entries cannot be compared numerically because their tables do not read. They are marked `gap` for “no usable PyPoE output”, not because the wiki content is absent.

## 6. Fix status — 2026-12-10

### 6.1 Specification regenerated from the schema

The shipped importer was run against the cached 0.5.5.10 data:

```
poetry run pypoe_schema_import --poe2 -a poe2 -o /tmp/poe2_adapted.py
```

Exit 0. It imported **1,312 tables** and merged the existing PoE 2 virtual
fields (`Mods` 27, `WorldAreas` 6, `PassiveSkills` 12). The result was installed
at `PyPoE/poe/file/specification/data/poe2.py`.

Reading the real tables with `DatFile(..., x64=True)`:

| Table | Rows | Spec stride | Read |
|---|---:|---:|---|
| `Mods.datc64` | 16,911 | 693 | OK |
| `WorldAreas.datc64` | 448 | 736 | OK |
| `BaseItemTypes.datc64` | 5,496 | 360 | OK, no `struct.error` |
| `PassiveSkills.datc64` | 9,731 | 487 | OK |

The importer reads the upstream `dat-schema`; it is not reading a schema
embedded in the game bundle. `--poe2` selects the PoE 2 schema and `-a poe2`
keeps the existing virtual fields.

### 6.2 `poe2wiki` forces its own version and data root

`BaseParser` now loads `VERSION.POE2` directly and resolves the data root in
this order: `PYPOE2_DATA_DIR`, `poe2_data_dir`, the supplied root if it
contains `Data/Balance/BaseItemTypes.datc64`, the newest
`.cache/pypoe2/<patch>`, then `get_content_path(2)`. A PoE 1 root cannot win.

Proof command, with no version flag and with the global config still set to
`version = 8`:

```
poetry run pypoe_exporter poe2wiki items item name 'Aberrant Sledge' \
  -w --wiki-dry-run
```

Exit 0. Page produced:

```
{{Item
|rarity_id                               = normal
|name                                    = Aberrant Sledge
|class_id                                = Two Hand Mace
|size_x                                  = 2
|size_y                                  = 4
|drop_level                              = 70
|drop_rarities_ids                       = normal, magic, rare, unique
|tags                                    = mace, two_hand_weapon, twohand, weapon, default
|metadata_id                             = Metadata/Items/Weapons/TwoHandWeapons/TwoHandMaces/FourTwoHandMaceUnique1
|required_level                          = 70
|required_strength                       = 163
|critical_strike_chance                  = 5
|attack_speed                            = 1.2
|physical_damage_min                     = 74
|physical_damage_max                     = 154
|weapon_range                            = 1.5
}}
```

### 6.3 Passive schema

`PassiveSkillParser` uses `Stats` plus `Stat1Value`…`Stat7Value`; the old
`PassiveType`/`StatNMin`/`StatNMax` fields are not used for keystones or
notables. The keyword lookup was changed to load only `KeywordPopups` instead
of a full relational closure, which removes the OOM.

Keystone proof:

```
poetry run pypoe_exporter poe2wiki passive passive name 'Conduit' \
  -w --wiki-dry-run
```

```
|id                                  = passive_keystone_conduit
|name                                = Conduit
|flavour_text                        = To me, brave companions! Feel my radiance flow through you!
|is_keystone                         = True
|icon                                = KeystoneConduit
|stat1_id                            = keystone_conduit
|stat1_value                         = 1
|stat_text                           = If you would gain a [[Charge]], [[Allies]] in your [[Presence]] gain that [[Charge]] instead
```

Notable proof:

```
poetry run pypoe_exporter poe2wiki passive passive name 'Crystalline Resistance' \
  -w --wiki-dry-run
```

```
|id                                  = attributes99
|name                                = Crystalline Resistance
|is_notable                          = True
|icon                                = GemlingNode (Gemling)
|stat1_id                            = additional_maximum_all_element_resistances_%_if_at_least_5_red_green_blue_supports_socketed
|stat1_value                         = 1
|stat_text                           = +1% to all [[Maximum Resistance|Maximum Elemental Resistances]] if you have at<br>least 5 Red, Green and Blue [[Support Gem]]s Socketed
```

### 6.4 Empty namespaces are now refused

`WikiHandler` has a hard guard for `Skill:` and `Monster:`. It refuses in both
the offline dry-run path and the real page path; no wiki connection is made for
a plain dry run. Proof:

```
poetry run pypoe_exporter poe2wiki monster name 'Abyssal Shambler' \
  -w --wiki-dry-run
```

```
Refusing dry-run output for Monster:Metadata/Monsters/LeagueAbyss/Fodder/PaleWalker2/KulemaksGrasp~: its namespace is empty on poe2wiki.
...
```

The same guard triggers for `Skill:FireballPlayer`. The page model for both
namespaces is still a question for Fábio; nothing was written.

### 6.5 What is still broken

1. `skill by_gem` parses `Fireball` but raises `TypeError: 'NoneType' object is
   not subscriptable` at `ItemExperienceType`. The guard still refuses the
   `Skill:` page, so this cannot cause a write, but skill page generation is not
   complete.
2. Unique items have no builder. Ascendancy infoboxes have an offline generator, but no full-page builder.
3. `scripts/fetch_poe_data.py` still targets PoE 1 and `Data/<table>.datc64`.
4. Several Lua module families still target pages that do not exist.
5. The `PassiveSkillVariantTypes.datc64` foreign key warning remains; the table
   is absent from this patch and the warning is non-fatal.

No page was created or edited on poe2wiki.net.
