# Plan: keep the PoE wikis up to date

**Current priority.** This rollout comes before the [complete client export master plan](complete-client-export.md), which remains the long-term goal.

**Goal:** after a patch, an editor can turn the right game data into wiki-ready
wikitext or Lua, see what would change, and verify the update. Start with one
real topic. A full client archive is not required.

**Data quality:** see the [pinned client audit](wiki-data-audit.md). The workflow checks below do not certify complete or correct live content.

**Historical data note.** The local game caches and wiki snapshots behind the
build and snapshot counts in this plan are not retained in this checkout. Those
counts are historical observations and cannot be reproduced here.

## What works today

- [x] **Both games:** select local data in the TUI and use the [CLI exporters](../guides/export.md#search-and-save) for supported items, modifiers, passives, other pages and Lua modules. Support varies by game.
- [x] **PoE 2:** preview and save individual item, gem and unique drafts in the TUI. `batch export` writes local drafts; it does not edit the wiki.
- [x] **PoE2Wiki:** [preview a release](../guides/release.md#review-a-release) by topic against live pages or an audit snapshot. Existing reports contain diffs, failures and page decisions.
- [x] **PoE2Wiki:** publish eligible changes with revision checks, edit limits and save verification. Specific base items also have a separate [saved-plan workflow](../guides/release.md#review-specific-base-items).

## Implementation plan: backend → CLI → TUI, one resource at a time

**Start with the PoE 2 gem backend audit.** Work across each row from left to
right before moving down. Do not audit every backend before delivering the
first usable resource. Reuse any existing functionality that passes the checks.

| Order | Resource | PoE 2 release topic | Backend: audit and fix | CLI: validate | TUI: integrate |
| ---: | --- | --- | --- | --- | --- |
| 1 | Gems | `gem` | [Verified](../../tests/integration/test_wiki_updates.py) | [Verified](../../tests/unit/wiki/poe2/test_wiki_release.py) | [Verified](../../tests/unit/tui/test_wiki_updates_tui.py) |
| 2 | Base items | `item` | [Verified](../../tests/integration/test_wiki_updates.py) | [Verified](../../tests/unit/wiki/poe2/test_poe2_builder_workflow.py) | [Verified](../../tests/unit/tui/test_wiki_updates_tui.py) |
| 3 | Modifiers | `mod` | [Verified](../../tests/integration/test_wiki_updates.py) | [Verified](../../tests/unit/wiki/poe2/test_poe2_mods_custom_hidden.py) | [Verified](../../tests/unit/tui/test_wiki_updates_tui.py) |
| 4 | Passive skills | `passive` | [Verified](../../tests/integration/test_wiki_updates.py) | [Verified](../../tests/unit/wiki/poe2/test_local_release.py) | [Verified](../../tests/unit/tui/test_wiki_updates_tui.py) |
| 5 | Areas | `area` | [Verified](../../tests/integration/test_wiki_updates.py) | [Verified](../../tests/unit/wiki/poe2/test_local_release.py) | [Verified](../../tests/unit/tui/test_wiki_updates_tui.py) |
| 6 | Ascendancies | `ascendancy` | [Verified](../../tests/integration/test_wiki_updates.py) | [Verified](../../tests/unit/wiki/poe2/test_local_release.py) | [Verified](../../tests/unit/tui/test_wiki_updates_tui.py) |
| 7 | Lua modules | `module` | [Verified](../../tests/integration/wiki_modules.lua) | [Verified](../../tests/integration/test_wiki_updates.py) | [Verified](../../tests/integration/test_wiki_editor.py) |
| 8 | Game tables | `data` | [Verified](../../tests/integration/wiki_tables.lua) | [Verified](../../tests/integration/test_wiki_updates.py) | [Verified](../../tests/integration/test_wiki_editor.py) |

The tracker records **validation for this rollout**, not whether code exists.
Mark a cell done when its phase passes, linking the test or review evidence.
Use the same checks for supported PoE 1 local exports, starting with base items
and modifiers. Track those separately from PoE 2 release previews; a pass for
one game does not establish support for the other.

The adversarial recheck added regressions for [mismatched gem projections](../../tests/unit/wiki/poe2/test_wiki_release.py)
and [conflicting local build pins](../../tests/integration/test_fetch_cli.py).
The six article checks passed again in that historical run on PoE 2 `1.0.0.2.8`. All 13 Lua drafts
matched the CLI and loaded in Lua 5.1. The module preview flags 31 pack entries
without a monster, eight inconsistent additional monster counts and three
keyword links without a client ID. These need editor review.

That historical build produced 1,096 readable tables (544,001 rows) and 1,836 Lua
data pages. A complete offline replay proposed zero changes. The CLI
returned 1 and kept its reports for 11 unknown tables. Another 18 readable
tables have missing or duplicate keys. Check `unindexed` in `tables.json`
for exact row numbers. The 302 absent schema entries have no client file.

### Reviewed batches and remaining work

The [shared workflow](../guides/release.md#select-and-publish-from-the-tui)
covers gems, items, modifiers, passives, areas and ascendancies. The TUI
saves selected preview rows. A separate live confirmation invokes the same
release CLI with an edit limit and the selection's SHA-256. Each new patch
needs a fresh comparison. The [release tests](../../tests/unit/wiki/poe2/test_wiki_release.py)
use a simulated wiki for all six topics. The [keyboard tests](../../tests/unit/tui/test_wiki_updates_tui.py)
cover selection, cancellation, offline restrictions and simulated submission.

Remaining work as of 2026-12-14, using the English 1.0.0.3.3 client and a
read-only snapshot of Item transclusions, potential targets and gem readers
(neither artifact is retained in this checkout; these counts are historical):

- [ ] Resolve the six client tooltip holds. Check Summon Companion and
  Crossbow Shot for ammunition and companion effects, Elemental Siphon and
  Conduit of the Stormy Seas for radius text, Parry for its dash stun timer,
  and Hoarfrost for an unused trigger label and untranslated damage.
- [ ] Review the wiki decisions separately. The snapshot produced 875 possible
  updates, 309 possible creations and 199 held records, including historical
  pages. Leave conflicting titles and IDs untouched until confirmed. The six
  fully ambiguous titles are Claw Stab, Elemental Penetration, Fragment,
  Parry, Rending Dash and Storm Caster. Recheck availability before creation.
- [ ] Review and test the compact stylesheet and Skill and Item modules in a
  wiki sandbox before deployment. No live reader or page changes have been made.
- [ ] Pilot one approved article and verify its saved revision, render and
  Cargo rows before scaling up. Verify the 52 proposed new item-granted skill
  articles, the Coiling Bolts ID correction and 12 item corrections separately.
  For Agnar, confirm FangsOfAgnarDividePlayer exists in Cargo before changing
  the item's inherent skill ID. Avoid duplicate creation in the general batch.
- [ ] Run the full suite after the TUI changes. Repeat the two PoE 1 pinned
  checks below. Live publishing has only been exercised with simulated writes.

### PoE 1 local exports

| Resource | Workflow | Validation |
| --- | --- | --- |
| Base items | **Home → Export → Base items**, or `item export --game 1 --all --exclude-gems --data-dir CLIENT_DIR --output-dir items` | [TUI command checked](../../tests/unit/tui/test_wiki_updates_tui.py). Pinned-client output recheck pending. |
| Modifiers | **Home → Export → Modifiers**, or `mod export --game 1 --all --data-dir CLIENT_DIR --output-dir mods` | [TUI command checked](../../tests/unit/tui/test_wiki_updates_tui.py). Pinned-client output recheck pending. |

## Checklist for each resource

### Phase 1 — Backend: audit and fix the data

- [ ] Compare generated fields with a pinned build and representative source records. Check schema layouts, missing fields, variants, references and translations used by this resource.
- [ ] Fix demonstrated mapping, formatting and template errors in the backend. Check the resulting wikitext or Lua against the wiki's expected format.
- [ ] For page updates, match the correct identity, change only managed fields and preserve editor-written content. Report ambiguous matches, unsupported records and missing inputs instead of guessing.
- [ ] Add regression fixtures for each correction, including the expected output or reason for withholding an edit.

**Pass:** backend tests demonstrate correct output without either interface.
For comparisons, a changed record produces only the intended changes, an
unchanged record produces no edit, and ambiguous data produces a visible reason
instead of an unsafe proposal.

### Phase 2 — CLI: expose and validate the backend

- [ ] Run the same fixtures through the existing command. Add missing selectors, single or bulk export, filters and file or directory destinations only where editors need them.
- [ ] Pass the selected game, build and data source explicitly where supported. Report mismatched builds or missing files without switching sources or downloading silently. Require explicit live access; test comparisons with an [offline snapshot](../guides/release.md#compare-against-a-saved-wiki) or fake wiki.
- [ ] Expose the operation through a validated [CLI invocation](../../pypoe/cli/contract.py). Make outputs, failure status and any partial reports identifiable without parsing human console messages.

**Pass:** the CLI reproduces backend output and decisions independently of the
TUI. Test a successful run and a failure. No automated test makes live edits.

### Phase 3 — TUI: integrate the validated command

- [ ] Let editors browse and select records or a release topic, review the source, and configure supported output options. Show only operations available for that game.
- [ ] Run the validated CLI invocation in the background. Show progress, output paths and errors. Allow bulk exports to a new destination without requiring a successful preview.
- [ ] For release previews, show proposed differences and unresolved records. Keep partial results visible. Do not implement matching, field ownership or publishing in the screen.

**Pass:** the same selection produces the same files or page decisions as the
CLI, including failures and results larger than the preview buffer. No TUI
credentials or live writes are required.

## First resource: PoE 2 gems

1. **Backend:** follow a changed gem, an unchanged gem and an ambiguous variant through the [gem projection](../../pypoe/wiki/poe2/gems/projection.py), [release inventory](../../pypoe/cli/release_inventory.py) and [page comparison](../../pypoe/wiki/poe2/publishing/release/compare.py). Check English values against the client and extend the [release tests](../../tests/unit/wiki/poe2/test_wiki_release.py) for gaps.
2. **CLI:** validate [release preview](../../pypoe/cli/commands/wiki_release.py) using the same build and snapshot. Ensure two runs sharing `--state-dir` can each locate their own [reports](../../pypoe/wiki/poe2/publishing/release/log.py), even on partial failure. Never guess the newest directory.
3. **TUI:** use **Wiki → Compare pages → Gems**. Show live versus snapshot mode, `report.json` totals and completion, `todos.jsonl` problems first, and a selected title's `plan.jsonl` before/after diff. Link to `coverage.jsonl` and `gems.json`. An incomplete snapshot can make pages look missing; completion is not approval.

For a live comparison with the matching build cached, replace `BUILD` with the
exact client version. This reads the wiki and writes local reports only:

```sh
pypoe release preview --live --patch BUILD --topic gem --state-dir releases
```

Reuse this flow for later topics. For `data`, inspect `tables.json` for
unreadable tables. Treat `unique` as external reference data, not a fresh
client export. Use `todo` for editor follow-up.

## How an editor finishes the update

1. Review the diff and flagged records. Check changed gem values and [wiki readers](../guides/poe2-skill-rendering.md). Fix incorrect exports or schema mismatches before publishing; leave ambiguous edits for manual review.
2. For PoE2Wiki, follow the [publishing guide](../guides/release.md#publish-a-reviewed-selection) from the CLI. Keep the same build, source, topic and state directory. Start with `--limit 1` and leave article creation and reader installation off unless explicitly reviewed. **Release publishing compares live pages again.** Use `--reviewed` to narrow the comparison to exact approved article changes. Specific base items also support `wiki preview --save-plan` and `wiki apply`.
3. Check the saved revision, rendered page and affected lists or Cargo rows. Increase the limit only after the pilot looks right. Preview again to find remaining changes. If interrupted, retain the baseline and edit journal and [check live history before retrying](../guides/release.md#credentials-and-recovery).
4. For PoE 1, use local wikitext or Lua exports and review changes in the target wiki editor. Do not send PoE 1 content through the PoE2Wiki publisher.

**Patch completion:** for the chosen topics, verify intended edits and leave a
short list of unresolved pages with reasons. A successful export alone does not
mean the wiki is current.

## Out of scope for this rollout

Keep publishing in the existing CLI. The TUI can invoke it for an explicitly
confirmed batch. Do not add TUI credential prompts, a new
job database, another manifest format or a second diff engine. Reuse scoped
build downloads, release logs and recovery. Defer full-client extraction, media
conversion, archive deduplication, restoration, generic build comparison and
schema/search tooling to the long-term roadmap.
