# Architectural replacement decision (Batch 0)

**Historical measurements.** The line counts and timings below come from the
referenced commits and local game caches that are not retained in this
checkout. They record earlier runs and cannot be reproduced here.

References: `4d06ac99` (size and behavior) and `a7d141b5` (pre-redesign).
Run `python tools/redesign/inventory.py REV > inventory.json` on each. Counts
exclude only the three generated base schema modules, not the patch or rules.

| Tracked production Python | original | pre-redesign |
|---|---:|---:|
| Lines | 49,637 | 47,542 |
| Files | 210 | 216 |
| AST statements, including imports and definitions | 26,610 | 26,272 |
| Functions including methods and nested definitions | 2,079 | 2,077 |
| Classes | 360 | 361 |
| Non-private top-level function/class names (not necessarily API) | 743 | 748 |
| Functions whose entire body is `return call(...)` | 113 | 127 |

The inventory includes each module's functions and spans, bases, assignments,
cache references, consumers and dynamic import sites. These are inspection
leads, not proof of dead code. 49 modules have one static consumer. Thirteen
nontrivial modules with none are game builders loaded via the catalog.
Three pairs of functions of at least five lines have identical AST bodies;
that excludes semantic duplication. Counts don't include dynamic edges,
implicit parent package imports or framework callbacks. A local import can
break an initialization cycle without breaking a dependency cycle.

## Behavior to preserve

The runnable CLI inventory and argument cardinalities live in `_ROUTES` in
`tests/unit/test_cli_contract.py` (40 routes). Keep it independent of the
implementation. The following are the paths to exercise, not proposed layers.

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
trusted replacement for either. Do not count these as redundant by name.

## Alternatives and deletion ledger

A. More helper extraction: reject. The statement count fell only 1.27% and
the module count rose. B. Direct operations with one data owner, two game
adapters and thin views: the following **disjoint upper bounds** charge whole
files to each proposed replacement, including code which must survive.

| Replacement | Files under PyPoE (omit .py) | Gross lines | Retain in replacement |
|---|---|---:|---|
| Direct operations | cli/{arguments,contract,data_paths,frontend,resources}, export/{catalog,jobs,options} | 2,172 | argument grammar, help, isolated worker protocol, selectors and window order |
| One reader | game/formats/{common/__init__,common/cache,dat} | 1,289 | binary casts, row offsets, raw keys, deferred relations and public read APIs |
| Direct domain projection | wiki/{parser_base,model,selection,poe1/parser,poe2/parser} | 936 | native relationships, translation context, identity and failure policy |
| Release transitions | wiki/workflow, wiki/release/{__init__,state,review,selection,approval} | 1,840 | immutable approval, drift detection, review recovery and write gates |
| Native Textual interactions | tui/{browser,review,wiki_updates,manage,choices,appearance,feedback,controls} | 4,963 | rendering, input, focus, progress, cancellation and confirmations |
| Total | | 11,200 | **Net = 11,200 minus all replacement code** |

C. Replace whole subsystems instead. CLI 4,101 + export 1,532 + TUI 10,477
+ shared wiki 3,052 = 19,162. Even free replacements miss the 24,818 ceiling
by 3,562 lines (3,574 against the allocated 24,806). Including all release
and wiki I/O adds 7,333. This leaves **3,771 lines** for replacing all five
areas if the clients (11,615), game (8,326) and other code (1,106) remain.
Here release means `wiki/release`, `wiki/poe2/publishing` and wiki modules
`api, workflow, snapshot, sites, audit, preview_cache, job_api, artwork`;
client means the rest of `wiki/poe1` and `wiki/poe2`; shared means the remainder.

Even assuming 50% savings across those 26,495 lines, the two clients and game
would still need to lose at least 9,477 of 19,941 lines. Game comprises formats
3,464, schemas 1,864, storage 1,243, sources 860, constants 625 and other 270.
For scale, both item exception lists, PoE 1 link rules, PoE 2 keyword rules and
the hand-written patch alone occupy 3,252 lines. No estimate treats those rules
as disposable. The original proposed budgets assume, rather than demonstrate,
replacement costs. **Gate A fails for the 50% rewrite.** This is not a lower
bound on every possible implementation. Do not spend a fictitious deletion
budget. Correctness regressions found by differential testing are independent
of the rewrite and must be fixed before accepting the baseline.

## Dependency experiment

Excluding explicit `TYPE_CHECKING` guards, static mutually reachable groups
contain 12, 23, 2 and 2 modules (original: 12, 20, 2, 2). Simulating removal
of the following 13 edges leaves no nontrivial static group. This is a proposed
ownership change, **not** a measured LOC saving or a production change:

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

From the repository root with the pinned local caches, run
`python tools/redesign/baseline.py 4d06ac99 a7d141b5`. Only run trusted refs.
Each case uses three fresh offline interpreters per revision. All nine stdout
hashes matched. Timings are descriptive, not speedup claims: sequential runs
share the OS cache. Median wall milliseconds, original → pre-redesign:
version 218→234, Widowhail 466→485, Ice Nova 4309→3872; PoE 1/2 ItemClasses
1912→808 / 1218→1094, Crude Bow 2162→984 / 2300→1325, areas 0:30
1644→1026 / 1091→1077.

Run the full-client commands in `redesign.md` from isolated archives of each
ref with the same interpreter and explicit roots. PoE 2 1.0.0.4.3, one batch
per ref excluding gems: 31,102 pages, 24,586,939 bytes, zero failures, matching
`ffa6af49…63b99`; CPU 12.631→11.460 seconds, sampled peak 622.8→550.3 MiB.
PoE 1 3.30.0.9.2: 78,220 pairs (`8460bfbb…ae9b6`) → 36,875 pairs with
`FAILED mods: ... ambiguous AlternateTreeVersionKeystones.dat64 lookup`.
The smaller sample did not exercise this failure. A nonzero job status or
missing pages invalidates performance comparisons regardless of speed.

## Correctness exception: PoE 1 modifier export

The client description `alternate_tree_version_keystone 3 1 4` writes slot 3
using the original stat value, tree version and internal revision. The 28
keystone rows repeat `StatValue`; the result column is `Conqueror`, not
`Name`. Before the refactor a missing `Name` triggered a placeholder. At
`a7d141b5` the ambiguous single-column lookup aborted the entire modifier job.
A ranged roll or an absent full key must not guess a name. For example,
`UniqueJewelAlternateTreeAbyssMurderous` requests revision 1 while the table
only names Tecrod for revision 0. Keep the placeholder there. Duplicate full
keys are errors. These rules apply before any publication decision.

With the correction, the pinned PoE 1 run completed all 41,345 modifiers and
78,220 ordered title/text pairs, zero failures, 123,848,109 bytes, SHA-256
`920dd03af00f1b4cbffcdbb451c77e549b593e7f9d9902dd347e5cea37f7d1a0`.
Compared with `4d06ac99`, every title was identical in order, and 78,177
bodies matched byte for byte. All 24 changed passives contained the same lines
in a different order. The other 19 bodies added `granted_buff_id` and
`granted_buff_value`; each had exactly one `BuffTemplate2` entry, and the ID
and radius matched the referenced definition and `AuraRadius`. These are
pre-existing projection differences, not changes to alternate-tree wording.
No expected hashes in tests were rewritten.
