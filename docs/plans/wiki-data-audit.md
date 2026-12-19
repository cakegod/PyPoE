# PoE2Wiki data audit — 2026-12-15

**Historical audit note.** The English `1.0.0.4.3` client cache and the
`.cache/verify-live/` artifacts referenced below are not present in this
checkout. Every build, snapshot and catalog count in this file is a historical
observation from that run and cannot be reproduced here.

## English PoE 2 `1.0.0.4.3` — local drafts, not cleared for bulk release

The [build service](https://data.exiledata.dev/current.json) reported `1.0.0.4.3`
at `2026-12-15T19:51:45Z`. All 214 downloaded files matched their recorded
lengths and SHA-256 digests. Bundle index SHA-256:
`5d467c0d5931f7c1703657437953725f7f6ec0f40a424e2b371f60562202c7a4`.
This verifies local consistency, not a publisher signature or a complete game
installation. The version is the export default, not a rolling live alias.

Of **31,958 article drafts**, 24,521 have no automatic hold, 54 more are
existing-page matches only, and **7,383 require review**. Unheld does not mean
approved. The combined build reproduced the individually audited article
fields, titles, IDs and holds, and all 13 module texts. No wiki pages were
modified. No sandbox rendering, server checks or in-game tooltip captures were
made. Unique items from a separate PoE2DB snapshot are not client-verified.

## Article coverage

There were no mismatches in **390,656 selected comparisons** against decoded
rows. These check values, not completeness or the meaning of every field.
Reasons for review overlap; skips are additional to the drafts.

| Topic | Drafts | Held | Comparisons | Scope and unresolved evidence |
| --- | ---: | ---: | ---: | --- |
| Gems | 1,383 | 380 | 8,350 | IDs, classes, sizes and 1,340 effect links; 43 uncut gems. Review includes 280 partial inputs, 177 missing public translations, six section-count warnings, five missing secondary progressions and two renderer warnings. 58 internal records and 94 excluded bases were not drafted. |
| Base items | 1,757 | 46 | 15,260 | Names, dimensions, projected drop levels, implicit, weapon, defence, attribute and stack values. Retained all nine numbered Atlas book names. Missing stack records, incomplete translations and unsupported levels remain held. 15 missing quest joins and one unnamed item skipped. 54 local labels are match-only. |
| Modifiers | 18,697 | 3,788 | 252,443 | All source IDs represented. Domains, generation types, groups, all linked stat ranges and spawn weights. 2,592 lack a description, 1,280 have unresolved translation IDs, 546 have nonstandard `MaxLevel`, 203 have incomplete inputs, 76 have unlinked amounts. Four have conflicting ranges on `dummy_stat_display_nothing`. |
| Passive skills | 9,569 | 3,164 | 106,674 | IDs, names, flags, ascendancies, linked values including zero and alternate ranges. 2,943 lack confirmed graph or replacement evidence. 22 have unlinked amounts. 180 missing names or IDs skipped. Graph absence does not prove a record is unused. |
| Areas | 525 | 5 | 7,875 | IDs, names, levels, flags, parents, modifiers, bosses, tags and filtered links. Two town drafts exclude connections to unconfirmed areas. Two unfinished texts and one conflicting text remain withheld. Eight explicit skips plus scene and selection filters. |
| Ascendancies | 27 | 0 | 54 | Names and flavour text on enabled rows. Does not establish class access or availability. |

### Why the holds changed

- Gem checks now follow each variant. Of 709 previously checked drafts with
  associated warnings, 369 now require review. The other 340 had private-only
  missing translations. None of the 1,003 checked drafts has a recorded
  partial-input or untranslated public-stat finding. This is not a tooltip match.
- Numeric slots and display text are separate. Zero and buff-owned modifier
  ranges and six passive zero slots are retained. Repeated unequal ranges
  never overwrite one another or supply a guessed translation. Independent
  lines are kept. Explicit `no_description` instructions are respected, and
  the Heist contract dictionary is used only for the corresponding records.
- A further 554 modifiers kept the same fields, including all 136 affected
  private stat IDs. Their missing private lines no longer trigger a hold when
  no description exists and public text is present. Empty effects, unknown
  publicity and incomplete translation inputs are not waived.
- Three client relationship tables link 543 previously held variants and
  overrides to on-graph nodes. These drafts did not inherit invented graph
  edges. Class and ascendancy overrides require an owner; disabled ascendancies
  are excluded. This does not certify player access to a variant.
- 39 items had an alternative quest, fruit or usable component without a
  `Stack` component. Missing currency rows are not required for them. All 18
  remaining stack-related missing joins are still held. Two hand-entered
  item levels are no longer asserted as client facts.

## Modules and game tables

**13 Lua modules:** 30,825 selected checks of IDs, names, references, weights,
counts, tags and keywords against the table catalog; no mismatches. Replaced
two obsolete keyword references with `Hit` and `Surpassing`. Of 40 remaining
findings, 31 null monster links keep their raw pack entries and eight unequal
count lists are stored without pairing. `IceFragment` has no verified client
ID. No monster or keyword has been substituted by similarity.

**All 1,107 indexed files** decoded. The catalog contains 1,019,943 records and
2,130 hashed data shards. Lua 5.1 read all **14,396,450 field positions** back
without discrepancies, including list values, nulls and 64-bit keys. This
compares the exporter to the decoder; it does not independently prove a schema.

- Ordinary DAT: 1,096 tables and 544,058 rows. Nine additional files exactly
  match the zero-row DAT encoding; no nonempty layout is inferred for them.
- `languages.dat`: 13 inline records. `mat_table.dat`: 355,758 pairs and
  120,114 spans covering 2,218,596 unsigned words. The records re-encode to
  the original bytes. These are structural labels, not inferred game semantics.
- 580 tables contain unknown field labels. 302 schema names are absent from
  the build, not empty tables. For the 5,402 rows with missing or ambiguous
  lookup keys in 18 tables, use `rowsForKey` or explicit row numbers. The
  single-key API must not pick a winner. All these positions were tested.

## Local artifacts and reproduction

When retained, the version-specific run is in `.cache/verify-live/` (ignored
by Git); that directory and the `1.0.0.4.3` cache are absent in this checkout.
Use `revised/` and `revised-catalog/` rather than older runs in the parent folder.

- `revised/drafts/{unheld,match-only,held,module}/`: JSONL with build, topic,
  game ID, title, status, match-only flag, hold and complete text. The module
  folder includes the modules with unresolved references; it is not an approval.
- `revised/summary.json`, `revised/findings.jsonl`, `revised/gems.json`: totals,
  keyed reasons, skips, private inputs, catalog limitations and gem details.
  Findings are not all errors. `revised-catalog/tables.json`, `catalog.lua`
  and `data/` contain the catalog report and Lua data.
- `revised/SHA256SUMS` covers 2,151 files. Check from `.cache/verify-live/`
  with `sha256sum --quiet -c revised/SHA256SUMS`. The local comparisons and
  packaging helpers are machine-local; the regression tests below are tracked.

Run the checked-in release tests from the repository root with Lua 5.1 and
an English cache (see [export](../guides/export.md) and [release](../guides/release.md)):

```sh
export PYPOE_DATA_DIR="$PWD/.cache/pypoe2/1.0.0.4.3"
.venv/bin/pytest -m slow tests/integration/test_wiki_updates.py tests/integration/test_wiki_editor.py
.venv/bin/pytest -m 'slow or not slow' tests/integration/test_cached_tables.py tests/integration/test_table_specifications.py
```

The generic DAT schema check still reports missing ordinary layouts; it is
separate from the special binary and exact-empty checks in the catalog tests.
Keep specific release holds until the missing inputs, associations, class or
quest availability, and rendered behavior can be independently established.
