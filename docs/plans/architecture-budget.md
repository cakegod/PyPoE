# Architectural replacement decision (Batch 0)

**Historical review record.** Line counts, memory use, timings and snapshot
totals from the earlier comparison depended on commits and local game caches
that are not retained in this checkout. Those unverified numbers were removed
from this document. Keep the behavior paths and ownership constraints below.

## Behavior to preserve

The runnable CLI inventory lives in `_ROUTES` in
`tests/unit/test_cli_contract.py`. Keep it independent of the implementation.
The following are the paths to exercise, not proposed layers.

| Capability | Current execution path; boundary that must survive |
|---|---|
| Settings, guide, help, completion, terminal | `frontend._execute` → `CommandParser` / `guide.start` / `Shell`; no hidden downloads or writes, literal operands, diagnostics on stderr |
| Build selection, download, verify, schema generation | `commands.data` → `game.source` / `schemas.generator`; distinguish pinned builds, explicit roots, recovery and offline refusal |
| Table discovery, JSON/Parquet, catalog | `commands.tables` / `commands.export` → `table_export` / `catalog_builder`; raw vs relational values, schema order, patch layouts, atomic destinations |
| Find and preview | `Source` → `GemReader` persistent `DataContext` or isolated `runner.run_cli`; aliases, languages, bounded previews, stale-result rejection, complete saves |
| Individual items and uniques | `commands.export._pages` → `_command` + `_options` → `select_pages` → `Record.emit` → `Draft` → `check_pages`; verify every exact operand before writing |
| Gems and skills | `commands.gem_*` / `gem_reader._serve` → `gem_variants` / `build_gem_drafts`; source reports, effects, progression, variants, audits, packages, artwork |
| Bulk items, skills, modifiers, passives, masteries, incursion, areas, monsters, ascendancies, maps, atlas, modules | `release_jobs` → `BatchJob.windows` → builder → `ExporterResult` → batch or inventory; preserve stable order, holds, skipped vs failed rows and per-format types |
| Compare, audit, offline copies, site export | `WikiTask.request` → `release_preview` → worker → `Comparison` → `workflow.compare`; snapshot/live exclusivity, cache ownership, no edits |
| Review, artwork, publish, verify | `ReviewScreen` / `commands.wiki` → `Review` → `Approval` → `Selection` → regenerated drafts → `ReleaseWriter` → verification; never trust editable drafts, preserve limits, journals, checksums, revision and site checks |
| Terminal state | `Shell`, `Choices`, `Browser`, `Manage`, `WikiUpdates`, `History`, `ReaderSetup`, `Artwork`, `PublishBatch`; preserve focus, search, resize, appearance, cancellation, progress, account separation and resumability |

Keep per-source table, translation and inheritance caches in `DataContext`;
those are not interchangeable with browser preview caches, downloaded bundle
manifests, wiki revisions or publication journals. `Record` is mutable before
identity validation, `Draft` is the rendered result; `ReviewedEdit` is not a
trusted replacement for either. Do not treat these as redundant by name.

## Alternatives and deletion ledger

A. More helper extraction: reject. B. Direct operations with one data owner,
two game adapters and thin views: a smaller replacement should own its state
directly instead of adding thin forwarding layers.

Replacing whole subsystems at once was not justified by the historical
comparison because the replacement would still need to retain game rules,
schemas, clients and release checks. The original budget assumed replacement
costs without demonstrating them. Gate A failed for that rewrite proposal.
Correctness regressions found by differential testing are independent of the
rewrite and must be fixed before accepting a baseline.

## Dependency ownership

Excluding explicit `TYPE_CHECKING` guards, these ownership changes should
remove static cycles without adding a production layer:

- `export.context` → `wiki.poe2.{assets,items,gems.source}`: make catalog
  consumers own choices and icon projections, not the underlying reader.
- `export.catalog` → `export.jobs`: resolve commands outside resource data.
- `wiki.assets` → `wiki.{poe1,poe2}.assets`: select the artwork operation at
  the caller rather than importing concrete implementations from shared types.
- `cli.guide` and `tui.reference` → `cli.frontend`: pass in dispatch and the
  real help tree respectively. Do not duplicate the route inventory.
- `tui.review` → `tui.{publish,artwork,wiki_updates}`: return the chosen action
  to the owning screen. `tui.picture` → `tui.readout`: use a leaf text formatter.
- `wiki.release.shared_icons` → `wiki.release.selection`: validate uploads in
  the selection owner before resolving shared icons.

## Differential evidence

When the pinned local caches are available, compare isolated archives of each
ref with the same interpreter and explicit roots. A nonzero job status or
missing pages invalidates performance comparisons regardless of speed. The
historical comparison found a real PoE 1 failure that a smaller sample did
not exercise.

## Correctness exception: PoE 1 modifier export

The client description `alternate_tree_version_keystone 3 1 4` writes a slot
using the original stat value, tree version and internal revision. Repeated
`StatValue` rows resolve to the `Conqueror` result column, not `Name`. Before
the refactor, a missing `Name` triggered a placeholder; later, an ambiguous
single-column lookup aborted the modifier job. A ranged roll or an absent
full key must not guess a name. Duplicate full keys are errors. These rules
apply before any publication decision.

The corrected comparison preserved title order and body text apart from
documented projection differences such as granted buff fields and line order.
No expected hashes in tests were rewritten.
