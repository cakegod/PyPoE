# PoE 2 gem tooltip parity

**Historical measurements.** The local `1.0.0.2.8` client cache,
`.cache/parity/` files and reference tooltip snapshots referenced below are not
retained in this checkout. The counts and comparison tables are historical
records and cannot be reproduced here. The commands remain current.

## Game-first verification

Use a same-build in-game capture for what is visible, client tables and CSD
translations for how to produce it, and PoE2DB as a secondary cross-check.
The website comparison below is not a pass/fail test for game fidelity.

### Findings from English build `1.0.0.2.8`

`GemEffects.GrantedEffectDisplayOrder` is populated on 39 of 1,494 rows.
Interpret its indices as `[GrantedEffect, *AdditionalGrantedEffects]`, not
individual stat sets. Move each group together, including all its secondary
hits. Empty slots still count. A partial list can omit an identical group
(Living Lightning I and II); preserve unique unlisted text pending confirmation.
Empty or invalid orders retain the original sequence. This is a data-derived
interpretation, not yet verified against live tooltips.

The offline audit changed 21 of 1,441 records without errors. Compared with
PoE2DB the number of flagged matches **increased** from 355 to 363, all changes
in tab or internal-reference findings. Prioritize captures of:

- Explosive Shot (`[1, 0]`): does Ammunition follow all three hit tabs?
- Siege of Time (`[0, 2, 1]`): does Halt the Flow precede Sand Dash?
- Living Lightning (`[0, 1, 2, 4]`): is the summon shown once or twice?

Reproduce the table investigation with:

```sh
blood/pypoe_blood table export --patch 1.0.0.2.8 --objects -o display.json \
  GemEffects GrantedEffects GrantedEffectStatSets GrantedEffectDisplayInfoRegrouping \
  ClientStrings CharacterSkillDisplayMods SkillGemInfo SkillMorphDisplay
```

`SkillGemInfo` contains instructional descriptions and video URLs, not ordered
stat lines. `CharacterSkillDisplayMods` has just seven rows (a key, a gem and a
flag). `SkillMorphDisplay` references buffs and icons. Both display regrouping
rows refer to monster skills. None provides a general rendered gem tooltip.
`ClientStrings` supplies templates such as `{0}s ({1} uses)`; the website
checker normalizes some such differences, while the capture checker does not.

### Compare a transcribed capture

Save the screenshot or clipboard text and transcribe only complete fields from
an **unsocketed**, unmodified English gem. Use the audit's `id` and `variant`,
not a localized name. Example schema with hypothetical tab order, **not** a
capture:

```json
{
  "build": "1.0.0.2.8", "language": "English", "context": "unsocketed",
  "captures": [{
    "source": "explosive-shot-15.png",
    "id": "Metadata/Items/Gem/SkillGemExplosiveShot",
    "variant": "ExplosiveShot", "level": 15,
    "observed": {"tabs": ["Projectile", "Explosion", "Secondary Explosion", "Ammunition"]}
  }]
}
```

```sh
blood/pypoe_blood gem check --offline --patch 1.0.0.2.8 --format json -o audit.json
```

The former capture comparator (`tools.client_tooltips`) was removed with the
Python tree; that comparator step is historical.

`observed` accepts ordered `tabs`, `tags`, `properties` (full `Label: value`
lines including requirements), and a `description` string. Omitted fields were
not scored by the removed comparator, which compared exact text against the
export at the selected level. `source` is a provenance label, not a file
the comparator read. Per-tab modifiers and quality
are still exported as ranges, not comparable to a single-level observation.
Do not use equipped skills, preview ranges or website data as live captures.

## Historical website baseline

Baseline: English build `1.0.0.2.8`, 2026-12-13, including the Acidic Concoction changes.
`blood/pypoe_blood gem check --offline --patch 1.0.0.2.8 --format json -o audit.json` produced
1,441 records. Of 1,340 public skills, 1,269 matched a unique PoE2DB tooltip;
68 variants were ambiguous and Companion, Soul Crystal and Spectre unmatched.
The comparison used visible English skill, spirit and support tooltip rows, normalized
punctuation and units, and compared sections separately. It flagged 3,289 differences
on 1,031 gems. These are review candidates, not a bug count. Counts below overlap.
Local evidence and scratch comparisons live in `.cache/parity/` (not distributed).

| Baseline finding | Gems |
| --- | ---: |
| Support tier lacks item level | 381 |
| Different tab structure | 215 |
| Secondary properties (122 attack, 59 cooldown, 56 level, 55 critical, 45 cast time) | 200 |
| Equipment wording | 198 |
| Unmatched reference modifiers | 166 |
| Standalone stored uses (112 single) | 134 |
| Projectile speed (86 header, 51 tab) | 132 |
| Quality differences (50 empty, 49 fewer lines) | 122 |
| Additional descriptions | 108 |
| Attribute floor | 107 |
| Missing requirements | 99 |
| Modifier absent in a particular tab | 91 |
| Potential numeric discrepancies | 70 |
| Per-second precision | 19 |
| Missing reservation multiplier | 9 |

Prioritize client evidence. All nine reservation multipliers were verified in
GrantedEffectsPerLevel. Of 50 blank quality blocks, 42 have quality on additional
skills rather than the primary skill. Verify applicability before combining them.
Check independent progression axes, ignored stats, alternate forms and explicitly
mapped projectile IDs. Do not copy website text, hidden debug rows or malformed
numbers. 304 gems have unmatched local modifiers and 56 have range order or
format differences; retain useful local data. A single base projectile is not a bonus.

## First implementation pass

Reran the same comparison on all 1,269 matches. Flags fell from 3,289 to
1,922 rows and from 1,031 to 517 distinct gems. No previously clean match
acquired a flag. The local exporter audited all 1,441 records without errors
(1,271 checked, 112 requiring review, 58 internal). Repeated section lines
can be legitimate inherited stats, so review counts need not fall with the diff.

| Comparison category | Before | After |
| --- | ---: | ---: |
| Support tier item level | 381 | 0 |
| Equipment wording | 198 | 1 |
| Secondary attack damage | 122 | 12 |
| Attribute floor | 107 | 0 |
| Missing requirements | 99 | 9 |
| Reservation multiplier | 9 | 0 |
| Per-second costs | 19 | 0 |
| Missing secondary levels | 56 | 2 |
| Quality differences (entirely blank) | 122 (50) | 49 (0) |
| Modifier numeric discrepancies | 70 | 38 |
| Projectile speeds, including secondary | 132 | 101 |

The preview derives support unlocks, low-level attribute display, cost precision
and cooldown grouping without changing raw progression values. The exporter
retains primary numeric quality slots separately from additional displayed bonuses,
including command targets and passive support effects.
Secondary properties and descriptions use their owner's client data. Triggered
support skills with independent progression use the supported gem's level range,
not the support's single level. Spell sections respect ignored stat IDs.
Projectile references are explicit; speeds are read from the selected build.

Next: verify the remaining projectile relationships and 49 quality differences,
review the 38 numeric differences and compare per-section modifiers. The comparison
counts additional descriptions even if the same text appears in a section; it also
flags client wording (e.g. "uses" vs "Times", level-copy hints) and may count
these as unmatched local modifiers. Do not equate every flag with missing data.
Regression coverage now lives in the native Blood test suite.

## Second implementation pass (baseline `de340e11`)

The original, two-way comparison now reports 1,638 rows on 486 gems (previously
1,922 on 517). It counts additional client lines, including repeated effects.
`gem check` exported 1,441 records without errors: 1,250 checked, 133 review and
58 internal. Repeated lines across tabs remain visible for review.

### Repeat the section-aware check

From the repository root after building the Blood CLI, choose a new output
path for the audit. The former section-aware checker (`tools.gem_parity`) was
removed with the Python tree; this comparison step is historical and read an
existing local reference snapshot without fetching or publishing.

```sh
blood/pypoe_blood gem check --offline --patch 1.0.0.2.8 --format json -o audit.json
```

`refs.json` was a JSON object keyed by reference identifier. Each value had a
`title`, a `tags` array and ordered `parts` pairs such as `["hybridHeader", "Blast"]`
and `["explicitMod", "Deals 10 damage"]`. The snapshot was local, not bundled.
The removed checker wrote a TSV of clean matches, unresolved names and each
finding with its tab. It was one-way: extra client information was not
penalized, and it normalized units, decimal precision and copy-level hints,
not different numbers.

Using the same checker and TUI projection for both export snapshots:

| Measure | Previous | Current |
| --- | ---: | ---: |
| Matched variants flagged | 475 | 355 |
| Reference differences (rows) | 1,498 | 763 |
| Secondary property rows | 105 | 14 |
| Header property rows | 70 | 26 |
| Content found under another tab | 651 | 224 |
| Tab structure rows | 191 | 63 |
| Quality rows | 37 | 16 |

No new matched name was flagged. Of 1,269 matches, 914 have no detected gap.
68 ambiguous variants and 3 unmatched ones remain outside this comparison.

Fixes include primary support scaling, explicit secondary multipliers and crit
offsets, socketed costs and cooldowns, varying stored uses, additional projectile
associations, inherited dual-wield modifiers, and autonomous Skeletal Cleric
skills. Triggered hits use the owning spell or warcry label and their own time.
Quality descriptions can use the visible base duration or cap without exporting
it as a quality bonus. Decimal ties round half up for per-minute damage and
millisecond precision handlers.

### Unresolved evidence and intentional differences

- 23 header and four secondary projectile speeds lack verified associations.
  Equal speeds are not unique IDs. Do not assign DefaultArrow just because a
  melee tooltip says 32.6 metres per second.
- Skeletal Brute and Frost Mage command Shattering Roar and Ice Armour in this
  build. The reference instead shows an older strike and Ice Bomb. Do not attach
  their six properties to different skills. Verify against a matching build.
- Recheck Soulbreaker's 11% first-level crit versus subsequent zeroes, Navira's
  two level ranges and Caltrops' zero attack time before changing those fields.
- The 356 explicit-modifier rows include 33 `Fires +1 Projectiles` references,
  split dual-wield translations, singular/plural differences, reversed ranges
  and unresolved numeric differences. Preserve a base count of one rather than
  reporting an extra shot. Review changed operands separately from tab placement.
- Keep intentionally hidden or unfinished effects out of the public output.
  `internal reference` and `other tab` are review categories, not missing stats.
