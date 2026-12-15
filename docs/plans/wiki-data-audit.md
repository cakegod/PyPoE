# PoE2Wiki data audit — 2026-12-15

**Not cleared for a bulk release.** This is an offline audit of English PoE 2
`1.0.0.2.8`, bundle index SHA-256
`d159a1e75b5dfd444ad7412b71c1e061110c70af0bbaa4b702044a9271511deb`.
All 212 files listed in the local manifest matched their SHA-256. The manifest
covers a subset of the client. A pinned build is not proof of the current live
patch, player availability, server rules, or the meaning of every DAT column.

## What the client supports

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

## Saved comparisons and next checks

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
