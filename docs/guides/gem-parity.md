# PoE 2 gem tooltip parity

Baseline: English build `1.0.0.2.8`, 2026-12-13, including the Acidic Concoction changes.
`pypoe gem check --offline --patch 1.0.0.2.8 --format json -o audit.json` produced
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
Regression coverage lives under `tests/unit/wiki/poe2/` and `tests/unit/tui/`.
