# PoE2Wiki data audit — 2026-12-15

## English PoE 2 `1.0.0.4.3` — not cleared for bulk release

The [build service](https://data.exiledata.dev/current.json) reported `1.0.0.4.3`
at `2026-12-15T19:18:26Z`. We downloaded that version from the game CDN,
including the separately requested `Data/mat_table.dat` bundle. All 214 files
matched the download manifest. Bundle index SHA-256:
`5d467c0d5931f7c1703657437953725f7f6ec0f40a424e2b371f60562202c7a4`.
This verifies local consistency, not a publisher signature or a complete game
installation. The version is now the export default, not a rolling live alias.

**31,958 article drafts; 8,815 held for review.** Holds are included in drafts.
An unheld draft is not a verified article. A separate local comparison found
no remaining differences in **384,419 selected article field comparisons**
after the Atlas book correction. Those comparisons check projected values,
not every available field or the completeness of the projection. No live wiki
edits, sandbox rendering or in-game tooltip observations were made. Unique
items from the separate PoE2DB snapshot are not client-verified.

| Topic | Drafts | Held | Evidence and outstanding gaps |
| --- | ---: | ---: | --- |
| Gems | 1,383 | 11 | 8,350 comparisons of IDs, classes, sizes, and 1,340 variant/effect links; 43 uncut gems. The gem audit also checks progression and descriptions. Five missing secondary-level findings and six tooltip holds. 58 internal records and 94 excluded bases were not drafted. See warning scope below. |
| Base items | 1,757 | 85 | 15,260 comparisons including names, dimensions, projected drop levels, implicit links, weapon, defence, attribute and stack values. Nine Atlas books now preserve the numbered client name separately from the page title. Six drafts assume missing translation inputs. 15 missing quest joins and one unnamed item skipped. 54 local labels are not automatic creation targets. |
| Modifiers | 18,697 | 5,005 | All source IDs represented. 246,218 comparisons including domains, generation types, groups, projected ranges and spawn weights. Holds include 76 rows with amounts but no stat ID, 1,225 with omitted zero ranges, 171 with omitted buff ranges, 546 with nonstandard `MaxLevel`, and 208 with incomplete translation inputs. Reasons overlap. 20 unheld drafts lack text but grant a buff or skill. |
| Passives | 9,569 | 3,709 | 106,662 comparisons including nonzero stat slots, flags and alternate ranges. 3,522 ordinary drafts lack graph membership. 22 rows have unlinked amounts, five have six omitted zero slots, and nine have incomplete translation inputs. Of 10,948 ordinary and 231 alternate rows, 180 lacked an ID/name, 1,275 were internal and 155 excluded as legacy. |
| Areas | 525 | 5 | 7,875 comparisons including flags, levels, parent, modifiers, bosses, tags and projected connections. Also checked loading screens and flavour sources. `G2_town` and `G4_town` have filtered connections. `G_Endgame_Town`, `MapSuburb` and `MapChateau` have conflicting or unfinished text. 33 of 558 rows not projected, including eight explicit skips. |
| Ascendancies | 27 | 0 | All 54 name and flavour fields matched. Ten of 37 rows disabled or internal. This template does not describe class mechanics. |
| Lua modules | 13 | — | Loaded under Lua 5.1; 30,825 checks of lookups, monster values, pack counts and object-template stats matched. 31 missing pack members, eight additional-count mismatches and three unmapped keywords remain. Maintainer review required. |
| Game tables | 1,096 readable | — | 544,058 rows, 1,836 hashed modules. All 12,016,986 field positions matched the packaged Lua reader. 11 tables lack schemas, 302 schema entries have no indexed client file, and 5,402 rows in 18 tables have missing or ambiguous keys. Use row numbers for those rows. |

### Limits on verification

- The gem check recorded 1,372 `checked` drafts. Capturing warnings per base
  during a second, identical projection associated **709 of those drafts**
  with untranslated stats (682) or partial translation inputs (276), with 249
  in both sets. These are **not** 709 confirmed errors or automatic holds.
  Some are internal flags like `base_is_projectile`. Determine which stats the
  game actually displays before treating the tooltips as verified. This warning
  count is from a separate diagnostic run, not the normal gem report.
- The 5,921 base rows include 1,757 item drafts, 1,383 gem bases, 152 other
  gem bases, 488 other internal/unnamed rows and 2,141 remaining undrafted
  rows. Exclusion rules do not prove an item or area is unavailable in game.
- The unsupported tables include `languages` (13 rows), `mat_table` (two
  rows) and nine empty tables. 578 readable tables contain `Unknown*` fields.
  The full field check uses the same DAT schema and decoder as the exporter.
  It tests transfer through the actual Lua reader, **not** an independent proof
  of field meaning, server rules, player availability or translation quality.
- Regenerate any old plans. Check build-specific tooltips and unresolved joins,
  compare against fresh wiki revisions, and verify templates, links and Cargo
  in a sandbox before publishing. See the [release guide](../guides/release.md).

### Repeat the pinned regression checks

```sh
uv run pypoe build download --patch 1.0.0.4.3
uv run pypoe build download --patch 1.0.0.4.3 --table Data/mat_table.dat
uv run pypoe build verify --patch 1.0.0.4.3
PYPOE_DATA_DIR="$PWD/.cache/pypoe2/1.0.0.4.3" uv run pytest -m 'slow or not slow' \
  tests/integration/test_wiki_updates.py tests/integration/test_cached_tables.py \
  tests/integration/test_table_specifications.py
```

Install Lua 5.1 for the module and full table-reader tests. The release tests
use a deliberately small offline wiki. The schema suite skips unavailable
inputs; inspect skips and expected failures rather than counting them as passes.
The regression suite includes the full field transfer check and selected
article checks, not all the one-off diagnostic counts above.

---

## Historical audit: `1.0.0.2.8` before cache repair

The observations below describe the **earlier** export and cache only. Both
missing bundles were subsequently retrieved for that build. Its earlier failed
table tests are not results for `1.0.0.4.3`.

**Not cleared for a bulk release.** This is an offline audit of English PoE 2
`1.0.0.2.8`, bundle index SHA-256
`d159a1e75b5dfd444ad7412b71c1e061110c70af0bbaa4b702044a9271511deb`.
All 212 files listed in the local manifest matched their SHA-256. The manifest
covers a subset of the client. A pinned build is not proof of the current live
patch, player availability, server rules, or the meaning of every DAT column.

### What the client supports

Counts are **drafts** after corrections, not live page counts. Holds are
included in drafts. Skips are reported separately and do not include every
filter (for example internal names). An unheld draft is not a verified article.

| Topic | Drafts | Held | Evidence and limitations |
| --- | ---: | ---: | --- |
| Gems | 1,383 | 11 | Checked item IDs, classes, sizes and 1,340 variant/effect links; 43 uncut gems. The gem audit also reports 58 internal records and 94 excluded bases. Five missing secondary-level findings and six tooltip holds remain. |
| Base items | 1,757 | 79 | Checked IDs, dimensions, drop levels, implicit links, and available weapon, defence, attribute and stack values. 15 missing quest records and one unnamed item skipped. Nine Atlas books use consolidated names without the client’s `I` suffix. Not all 5,921 base rows are independent public items. |
| Modifiers | 18,697 | 3,845 | All source IDs represented. Checked nonzero projected stat ranges, domains, generation types and spawn weights. 104 nonzero ranges in 76 records have no stat ID. 177 unheld drafts lack text but grant a buff or skill. Zero ranges, buff-specific exclusions and translated wording still need semantic review. |
| Passives | 9,569 | 3,686 | Checked regular nonzero stat slots, alternate ranges and graph membership. 10,948 ordinary and 231 alternate rows; 180 missing names/IDs, 1,275 internal names and 155 excluded legacy entries. Missing graph membership is not proof a skill is unavailable. |
| Areas | 525 | 3 | Of 558 rows, 33 were not exported, including eight explicitly skipped. Checked names, act, levels, flags, parent, boss, mod, tag and projected connection IDs. Conflicting or unfinished flavour text: `G_Endgame_Town`, `MapSuburb`, `MapChateau`. |
| Ascendancies | 27 | 0 | All 27 eligible names and flavour texts checked against 37 rows; ten internal or disabled. This template does not certify class mechanics. Four saved targets lacked a single top-level template: Master-at-Arms, Knight, Assassin and Infiltrator. |
| Lua modules | 13 | — | Loaded all drafts under Lua 5.1. Cross-checked lookups, monster data, pack counts and object-template stats. 31 missing monsters, eight count mismatches and three unmapped keywords remain. Drafts require maintainer review. |
| Game tables | 1,095 readable | — | 543,755 rows; 1,835 content-addressed modules. 12 failures, 302 schema entries without client files, 5,402 rows in 18 tables without a unique usable index key. Row-number lookup remains available on readable tables. |

The table audit compared decoded DAT values against the packaged Lua reader by
row number across 12,014,293 field positions, with no transfer discrepancies.
It used the same schema and decoder on both sides, **not** an independent proof
of layout or semantics. 577 readable tables contain `Unknown*` fields. The
module cross-check made 30,825 comparisons including type and lookup checks;
it did not validate all rendered descriptions or the live Scribunto environment.

`FilterSearchOptions` lacks its bundle. `mat_table` lacks both a bundle and a
schema. Ten other indexed tables have no schema. This cache is short of the
previous baseline by one supported table, 246 rows and one data module. The
three pinned table tests fail; do not lower their expectations. A failed
supported table now blocks staging unless its prior version can be retained
and verified. Retained versions and unsupported tables still prevent a claim
of complete current-build coverage.

### Saved comparisons and next checks

The Dec 14–15 saved previews are separate observations, **not** a coherent
live capture. Re-parsing 5,701 proposed article edits and matching game IDs to
current holds identified 174 proposals to withhold: four gems, 16 base items
and 154 modifiers. The sampled plans contained 1,184 gem, 518 item, 3,798 mod,
178 area and 23 ascendancy edits. The passive comparison was interrupted.
No live requests, renders, Cargo checks or writes were made during this audit.

- Regenerate plans. Never apply the old blanket three-slot belt override:
  four belts explicitly link one slot and 12 lack a direct slot link. Manual
  level exceptions need separate evidence. Check the restored currency fields
  for the 16 atlas, logbook and pinnacle-key items.
- Restore missing files from the **same build**, verify provenance, resolve
  schema gaps, and repeat the [pinned checks](../../tests/integration/test_wiki_updates.py):

  ```sh
  PYPOE_DATA_DIR="$PWD/.cache/pypoe2/1.0.0.2.8" uv run pytest -m slow tests/integration/test_wiki_updates.py
  ```

- Confirm the actual target patch. Obtain a fresh read-only capture, including
  renamed, historical and unmatched pages; repeat all comparisons, including
  passives and exhaustive item discovery. Check the six partial-translation
  warnings from the pinned article/module tests and resolve holds using client
  tooltips or other build-specific evidence. Do not equate omission with zero.
- Verify rendered templates, dependencies, links and Cargo results in a sandbox
  before any [approved publishing pilot](../guides/release.md). Saved revision
  equality alone does not establish correctness.
