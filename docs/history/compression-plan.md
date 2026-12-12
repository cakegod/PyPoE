# Whole-tree compression plan

Date: 2026-12-12  
Base commit: `18e1f374` (`fix/survey`)  
Mode: inventory and delete-first plan; no behaviour change.

## Method

Measurements come from a Python AST pass over every `.py` file in `PyPoE/`,
`tools/` and `scripts/`, plus a name and import scan of the whole repository
(`tests/`, `tools/`, `docs/`, `pyproject.toml`). No editor or generated file
was excluded. A name counts as unused only when the whole tree never reads it
as a `Name`, `Attribute` or string.

The export gates could not run on this VM. The download evidence is in
"Gate status" below. The suite, `ruff check`, `ruff format --check` and
`ty check` did run and pass.

## Size

| Scope | Files | Lines | Functions |
| --- | ---: | ---: | ---: |
| `PyPoE/` | 146 | 83,375 | 1,172 |
| `tools/` | 7 | 958 | 36 |
| `scripts/` | 1 | 11 | 0 |
| **Total** | **154** | **84,344** | **1,208** |

Generated schema data is 47,742 lines (57%). Hand-written code is 36,602 lines.

### Modules over 150 lines

| Module | Lines | Functions |
| --- | ---: | ---: |
| `PyPoE/game/schemas/poe2.py` | 16,734 | 0 |
| `PyPoE/game/schemas/poe1/generated.py` | 13,292 | 0 |
| `PyPoE/game/schemas/poe1/stable.py` | 8,533 | 0 |
| `PyPoE/game/schemas/poe1/_preview.py` | 8,220 | 1 |
| `PyPoE/game/formats/translations.py` | 3,253 | 100 |
| `PyPoE/wiki/poe1/parser.py` | 1,715 | 28 |
| `PyPoE/wiki/poe1/items.py` | 1,559 | 47 |
| `PyPoE/wiki/poe1/lua.py` | 1,215 | 18 |
| `PyPoE/game/storage/patch_server.py` | 1,089 | 24 |
| `PyPoE/wiki/poe2/items.py` | 984 | 23 |
| `PyPoE/game/constants/poe1.py` | 956 | 5 |
| `PyPoE/wiki/poe1/item_constants.py` | 947 | 0 |
| `PyPoE/game/formats/dat.py` | 940 | 68 |
| `PyPoE/game/storage/ggpk.py` | 909 | 44 |
| `PyPoE/game/constants/poe2.py` | 800 | 2 |
| `PyPoE/wiki/poe1/maps.py` | 799 | 22 |
| `PyPoE/wiki/poe2/item_constants.py` | 771 | 0 |
| `PyPoE/game/simulation/item.py` | 691 | 21 |
| `PyPoE/game/storage/bundle.py` | 678 | 46 |
| `PyPoE/cli/gem_audit.py` | 664 | 17 |
| `PyPoE/game/formats/common/__init__.py` | 599 | 26 |
| `PyPoE/wiki/poe2/parser.py` | 576 | 45 |
| `PyPoE/wiki/poe2/skills.py` | 485 | 14 |
| `tools/release/fetch_unique_snapshot.py` | 477 | 24 |
| `PyPoE/cli/export.py` | 473 | 9 |
| `PyPoE/wiki/poe2/batch.py` | 415 | 24 |
| `PyPoE/cli/fetch.py` | 410 | 21 |
| `PyPoE/game/formats/common/keyvalues.py` | 395 | 15 |
| `PyPoE/wiki/poe1/passives.py` | 393 | 5 |
| `PyPoE/wiki/poe1/skills.py` | 369 | 8 |
| `PyPoE/game/formats/_passive_graph.py` | 365 | 10 |
| `PyPoE/game/simulation/mods.py` | 362 | 10 |
| `PyPoE/cli/frontend.py` | 328 | 9 |
| `PyPoE/wiki/selection.py` | 321 | 37 |
| `PyPoE/game/formats/idt.py` | 311 | 9 |
| `PyPoE/wiki/poe2/gem_infobox.py` | 306 | 9 |
| `PyPoE/wiki/poe2/keyword_links.py` | 292 | 0 |
| `PyPoE/wiki/poe2/lua.py` | 289 | 15 |
| `PyPoE/game/storage/filesystem.py` | 282 | 9 |
| `PyPoE/wiki/poe2/passives.py` | 279 | 13 |
| `PyPoE/game/text.py` | 273 | 7 |
| `PyPoE/game/schemas/fields.py` | 269 | 12 |
| `PyPoE/wiki/parser_base.py` | 262 | 15 |
| `PyPoE/wiki/poe2/gem_source.py` | 259 | 10 |
| `PyPoE/wiki/poe2/update_api.py` | 255 | 11 |
| `PyPoE/wiki/poe2/gem_review.py` | 235 | 9 |
| `PyPoE/cli/wiki_release.py` | 234 | 4 |
| `PyPoE/cli/console.py` | 228 | 8 |
| `PyPoE/cli/wiki_update.py` | 228 | 8 |
| `PyPoE/wiki/poe2/release.py` | 227 | 8 |
| `PyPoE/game/schemas/generator/import_schema.py` | 219 | 8 |
| `PyPoE/wiki/poe1/mods.py` | 206 | 2 |
| `PyPoE/game/schemas/generator/virtual_fields.py` | 204 | 0 |
| `PyPoE/wiki/skill_progression.py` | 204 | 4 |
| `PyPoE/wiki/poe2/release_compare.py` | 201 | 5 |
| `PyPoE/wiki/poe2/audit.py` | 198 | 5 |
| `PyPoE/game/installation.py` | 195 | 6 |
| `PyPoE/wiki/poe2/site/__init__.py` | 191 | 7 |
| `PyPoE/cli/settings.py` | 190 | 13 |
| `PyPoE/cli/gem_package.py` | 189 | 3 |
| `PyPoE/wiki/images.py` | 188 | 12 |
| `PyPoE/game/simulation/poe1_formulas.py` | 185 | 4 |
| `PyPoE/wiki/poe2/wiki_snapshot.py` | 179 | 8 |
| `PyPoE/table_export/command.py` | 178 | 7 |
| `PyPoE/game/simulation/monster.py` | 177 | 6 |
| `PyPoE/wiki/poe1/areas.py` | 177 | 1 |
| `PyPoE/wiki/poe1/incursion.py` | 177 | 4 |
| `PyPoE/wiki/poe2/catalog.py` | 176 | 7 |
| `PyPoE/wiki/poe1/masteries.py` | 172 | 6 |
| `PyPoE/wiki/poe2/release_log.py` | 172 | 8 |
| `PyPoE/cli/data_paths.py` | 163 | 8 |
| `PyPoE/game/formats/idl.py` | 162 | 8 |
| `PyPoE/wiki/items.py` | 158 | 6 |
| `PyPoE/cli/release_build.py` | 157 | 4 |
| `PyPoE/support/containers.py` | 155 | 19 |

The four schema modules are generated data. They are measured, not edited:
compressing them would change data, not ideas. `poe1/item_constants.py` and
`poe2/item_constants.py` are declarative tables for the same reason.

## Dead code found

### Modules nothing imports (removed in `caf613b6`)

| Module | Lines | Evidence |
| --- | ---: | --- |
| `PyPoE/game/formats/dgr.py` | 119 | `DGRFile` is never imported. The name appears only as a schema column name in generated specs. |
| `PyPoE/game/formats/file_set.py` | 48 | `FileSet` and `FileSetEntry` appear only in `docs/history/concepts.md`. No code imports them. |
| `PyPoE/game/formats/tsi.py` | 27 | `TSIFile` is never imported. The name appears only as a schema column name in generated specs. |
| `PyPoE/game/simulation/monster.py` | 177 | `MonsterFactory` and `Monster` have no caller. `simulation/__init__.py` is empty. |

### Public names nothing reads (removed in `eec82449`)

| Name | Lines | Module |
| --- | ---: | --- |
| `ACTIVE_SKILL_TYPES` | 88 | `PyPoE/game/constants/poe1.py` |
| `ACTIVE_SKILL_TYPES` | 88 | `PyPoE/game/constants/poe2.py` |
| `OutOfBoundsWarning` | 2 | `PyPoE/wiki/poe1/mods.py` |
| `get_endgame_map_biomes` | 10 | `PyPoE/wiki/poe2/areas.py` |
| `_skip` | 2 | `PyPoE/wiki/poe2/items.py` |
| `_simple_conflict_factory` | 6 | `PyPoE/wiki/selection.py` |

The two `ACTIVE_SKILL_TYPES` enums are identical copies of a table no reader
uses. The other four are one-off helpers with no call and no export.

### Modules that look unused but are not

`PyPoE/wiki/poe1/{areas,incursion,items,lua,maps,masteries,mods,monsters,passives,skills}.py`
and `PyPoE/wiki/poe2/{areas,ascendancies,items,lua,mods,monsters,passives,skills}.py`
are imported by name from `PyPoE/cli/export.py` with `import_module`. The
generated schemas are loaded through `importlib` and `schemas.load()`. The
`tools/` and `scripts/` files run as programs. None of these are dead.

## Duplication found (merged in `ce040566`)

An exact-body scan (8 lines or more) found one real duplicate:

| Function | Lines each | Copies |
| --- | ---: | --- |
| `format_result_rows` | 30 | `PyPoE/wiki/poe1/parser.py`, `PyPoE/wiki/poe2/parser.py` |

`DEFAULT_INDENT = 32` is also defined in both parser modules. Both copies
represent one rule: a rendered template row uses the requested format and the
shared indent. They should live in `PyPoE/wiki/parser_base.py`.

The three `get_translation` definitions in `translations.py` are overloads,
not copies. No other function body repeats.

## Config and dependencies

Every declared dependency is read:

| Dependency | Import root | Uses |
| --- | --- | ---: |
| `brotli` | `brotli` | 3 |
| `colorama` | `colorama` | 2 |
| `configobj` | `configobj` | 1 |
| `mwparserfromhell` | `mwparserfromhell` | 12 |
| `numpy` | `numpy` | 3 |
| `pillow` | `PIL` | 9 |
| `pyooz` | `ooz` | 2 |
| `requests` | `requests` | 2 |
| `tqdm` | `tqdm` | 1 |
| `pyarrow` (extra) | `pyarrow` | 5 |

One config entry points at a file that no longer exists:
`PyPoE/game/formats/common/cache.py` is in the `ruff` per-file-ignores list, but
the module was removed. The `pytest` marker `dependency` describes an optional
plugin that is not installed; the live tests use it as metadata only, so it is
not dead.

## Ordered plan

1. **Delete the four unused modules.** No caller, no export, no test. Largest
   evidence: 371 lines. `DGRFile` and `TSIFile` also have parser bugs that no
   test protects.
2. **Delete the six unused names.** 196 lines, mostly two duplicated enum
   tables. No reader.
3. **Merge `format_result_rows` and `DEFAULT_INDENT`** into
   `PyPoE/wiki/parser_base.py`. One rule, one name, one place. Keep the
   `poe1.parser` and `poe2.parser` names as imports so existing import paths
   still work.
4. **Compress `translations.py`** (3,253 lines, biggest hand-written module).
   Target repeated read/lookup paths and dead compatibility branches. It has
   100 functions and the translation tests cover it.
5. **Compress `poe1/parser.py`** (1,715 lines, second biggest hand-written
   module). It is the shared base for every PoE 1 page builder and carries old
   branches. The `format_result_rows` merge is step 3 of this work.

Each step is one commit. After each commit: `pytest -q`, `ruff check`,
`ruff format --check`, `ty check`. The two page-hash gates are listed below but
are blocked on data, not on code.

## Gate status

The suite and static checks pass on `18e1f374`:

```text
745 passed, 59 skipped, 1489 deselected
ruff check: All checks passed
ruff format --check: All files already formatted
ty check: All checks passed
```

The export gates cannot run on this VM because the patch CDN no longer serves
the two builds:

| Build | Index | Bundle |
| --- | --- | --- |
| `1.0.0.1` | HTTP 404 | not reachable |
| `0.5.5.10` | HTTP 200, 116,446,613 bytes | every tested bundle HTTP 404 |

Tested bundle paths for `0.5.5.10` include
`Bundles2/Folders/data/00/balance.datc64.bundle.bin`,
`Bundles2/Tiny.VB.1.bundle.bin` and
`Bundles2/Content/art/models/charactersfour/animations/additivemovement/onerig.ast.bundle.bin`.
All return 404. The index `Last-Modified` is 2026-11-16, so the index outlived
the bundles it points to. A fresh clone has no cache, and the previous cache
is not in git (the repository is 8 MB).

Consequence at the time: the 1.0.0.1 dry run, the 0.5.5.10 exact run and the
CPU benchmark could not be produced. This section is history. On 2026-12-12
the live 1.0.0.2.5 build was fetched and the gate now runs; see
`docs/history/page-hash-baseline.md`. The 0.5.5.10 gate is retired because its
data is off the CDN.

## Result

All items below were done on `fix/survey` after this plan was written.

| Commit | Change | Code lines |
| --- | --- | ---: |
| `3762a363` | Download only schema tables, not discovered helper files | +3 / −1 |
| `00d42b48` | This plan | docs |
| `caf613b6` | Delete `dgr.py`, `tsi.py`, `file_set.py`, `simulation/monster.py` | −371 |
| `eec82449` | Delete two `ACTIVE_SKILL_TYPES` tables and four helpers | +1 / −209 |
| `ce040566` | Share `format_result_rows` and `DEFAULT_INDENT` | +25 / −73 |
| `225f3c46` | Share the keep-name conflict rule; delete the purchase-cost no-op | +17 / −85 |
| `9539c26f` | Delete the unused debug `diff` helpers and `TranslationFile.copy` | −96 |
| `31769e2a` | Delete a commented regex, a redundant guard, a dead handler, an empty constructor | +1 / −13 |
| `43497efb` | Delete a no-op tag lookup | −1 |
| `0a8ce278` | Delete an unused launcher and a stale lint path | −11 |

| Measure | Before | After |
| --- | ---: | ---: |
| Lines in `PyPoE/`, `tools/`, `scripts/` | 84,344 | 83,611 |
| Hand-written lines | 36,602 | 35,789 |
| `ty` diagnostics | 0 | 0 |
| Tests | 745 passed | 745 passed |
| `ruff check`, `ruff format --check` | pass | pass |

Module changes: `translations.py` 3,253 → 3,156; `poe1/parser.py`
1,715 → 1,675; `poe1/items.py` 1,559 → 1,498; `poe1/maps.py` 799 → 792;
`poe1/lua.py` 1,215 → 1,212; `constants/poe1.py` 956 → 866;
`constants/poe2.py` 800 → 710; `parser_base.py` 262 → 280 (the shared
function moved in).

The "before" column is `18e1f374`; the after count includes the fetch fix. Net
code change: −813 lines. The 1.0 record is `cbe41316...` from
`page-hash-baseline.md`; the stale `b1fc5ddb...` in `page_hash.py` was
corrected in this pass.

The live gate is PoE 2 1.0.0.2.6: 30,968 pages, 0 failures, 23,438,688 bytes
and `9a76ab00...`. It is identical to the kept 1.0.0.2.5 record. The CPU
baseline is 34.695 s, the minimum of three runs at `7950efb2`; the limit is
38.165 s. The 0.5.5.10 gate is retired because its data is off the CDN. See
`docs/history/page-hash-baseline.md`.

## Gate schedule

From 2026-12-12, a commit runs the suite, `ruff check`, `ruff format --check`,
`ty check` and the CPU benchmark. The PoE 2 page hash runs at least every
third commit. The full PoE 1 page gate runs once at the end of each turn and
before a release, not on every commit. Each turn's report says when every gate
last ran.

## PoE 1 wiki layer work

Date: 2026-12-12. The PoE 1 layer is the largest hand-written target left.
Work started only after a full page gate existed: twelve page outputs and
thirteen Lua modules, 78,220 pages, `cdbbde8e...`, 0 failures. The cache and
title-sorted page list are kept. The gate pins the `generated` schema and takes
about five minutes, so it runs once at the end of each turn and before a release.

| Commit | Change | Code lines |
| --- | --- | ---: |
| `c543fedb` | Save a sorted page list with each gate; share page framing | +81 / −28 |
| `e52661dc` | Full PoE 1 download and the PoE 1 page gate | +201 / −12 |
| `d1912e20` | Share `_index_for`; Harvest emitter; delete dead defaults | +27 / −85 |

| Module | Before | After |
| --- | ---: | ---: |
| `poe1/items.py` | 1,498 | 1,471 |
| `poe1/lua.py` | 1,110 | 1,093 |
| `poe1/maps.py` | 792 | 784 |
| **PoE 1 layer total** | **7,622** | **7,564** |

Deleted: the unused `_type_incubator` component; a commented-out purchase-cost
block; seven repeated `ADD_INCLUDE = False` defaults already set by the base
class. Replaced: eighteen hand-written "build index if missing" blocks now use
the existing `_index_for`; the last Lua envelope copy (Harvest) uses
`_add_modules`.

The gate added code rather than removing it: 178 lines for `poe1_hash.py` and
29 lines for the shared page stream. Those are gate infrastructure, not a
compression win, and are counted separately in the report.

Deleted: four unused modules (371 lines); two unused enum tables (176 lines);
`OutOfBoundsWarning`, `get_endgame_map_biomes`, `_skip`,
`_simple_conflict_factory` (20 lines); eight identical conflict handlers;
three dead parser helpers; the debug `diff` island; the no-op purchase-cost
method and its call; the always-empty drop-disabled switch; commented-out
code; and one unused launcher.

Merged: `format_result_rows` and `DEFAULT_INDENT` now live in
`PyPoE/wiki/parser_base.py`; the eight keep-name conflict handlers now use one
`_conflict_name` rule, the same name as the PoE 2 builder.

## Second whole-tree pass

Date: 2026-12-12, after `7950efb2`. Dead code first, then share the index rule,
then retire unused features. The 1.0.0.2.6 gate is identical to 2.5, so the
page hash also checks these edits.

| Commit | Change |
| --- | --- |
| `1a2405bf` | Record the live 1.0.0.2.6 gate; CPU policy |
| `b99d69ef` | Use `ensure_index` at 15 sites instead of rebuilding |
| `e221c896` | Delete no-op constructors, redundant defaults and unraised warnings |
| `36b43be7` | Delete the unused `_regex_format` in both item builders |
| `6039b65f` | Name the no-conflict rule; inline the one-call PSG wrapper |
| `a51e721a` | Retire `IDTFile` |
| `6587f091` | Retire `ItemParser` |
| `0f537b3a` | Retire the patch-server client |
| `d90d1dd5` | Delete `murmur2_32` and `_colorize_rgba` |
| `d370e51c` | Move the inter-wiki rules out of `poe1/parser.py` |
| `6be10231` | Delete three unused PoE 1 formulas |

| Measure | Before | After |
| --- | ---: | ---: |
| `PyPoE/` | 82,434 | 80,146 |
| `tools/` | 1,177 | 1,178 |
| **Total** | **83,611** | **81,324** |
| PoE 1 layer | 7,564 | 7,548 |
| Suite | 750 passed, 59 skipped | 723 passed, 59 skipped |

| Module | Before | After |
| --- | ---: | ---: |
| `wiki/poe1/items.py` | 1,471 | 1,460 |
| `wiki/poe1/parser.py` | 1,675 | 482 |
| `wiki/poe1/inter_wiki.py` | — | 1,192 |
| `wiki/poe1/maps.py` | 784 | 781 |
| `wiki/poe1/passives.py` | 392 | 391 |
| `wiki/poe2/items.py` | 976 | 972 |

Deleted: four constructors that only called `super`, five `ADD_INCLUDE = False`
defaults already set by the base class, `DuplicateKeyWarning`,
`OverriddenKeyWarning`, `UnknownIdentifierWarning`, a one-call regex helper,
two private image re-exports, and two unused item regex constants. The PoE 1
layer also lost three no-op conflict methods (one named `_conflict_none` rule
keeps the warning suppression) and one one-call PSG wrapper. The retired
`murmur2_32` lost its only caller with the patch client; private
`_colorize_rgba` had only a test caller. `armour_damage_reduction`,
`chance_to_hit` and `chance_to_evade` had no production reader and no test.

### Retired product features

| Feature | Commit | Why |
| --- | --- | --- |
| `IDTFile` | `a51e721a` | No production importer; its tests and `__all__` were its only users. |
| `ItemParser` | `6587f091` | No production importer; its tests and `__all__` were its only users. |
| Patch-server client | `0f537b3a` | No production importer; its live and unit tests were its only users. |

A first pass removed all three, then `b0c4168c` restored them because their
tests counted as users. Fábio retired them on 2026-12-12: a test is not a
reason to keep code. They stay in git history. The live marker and active docs
references are gone with the patch client.

Replaced: 15 more `build_index` calls now use `ensure_index`; the two
conditional builds in `poe2/parser.py` became one call each. This keeps indexes
built by another builder or tag handler instead of walking the table again.
Three test fakes now implement `ensure_index`, and all tests pass.

`wiki/poe1/items.py` was not split. Its 1,460 lines are one `ItemsParser` class:
the `_type_*` tables, their `_extra` hooks and the page assembly all share the
same parser state. The icon section is a smaller concern but still needs that
state. The useful work in this file was deletion: the re-export, the unused
regex, two duplicate index builds and three no-op conflict methods.

`wiki/poe1/parser.py` was split. Its 1,180-line inter-wiki table shares no
parser state, so it moved to `poe1/inter_wiki.py` and the parser fell from
1,671 to 482 lines. The new file adds three lines overall, but the logic is
readable without scrolling through data.

## Third whole-tree pass: outside PoE 1

Date: 2026-12-12, after `ddc01a44`. PoE 1 was already at 7,548 lines, so this
pass looked at the PoE 2 layer and the shared package.

| Commit | Change |
| --- | --- |
| `7e00f881` | Retire the spawn chance simulation API |
| `72d849f6` | Delete dead wiki helper code |
| `a07b0ffa` | Retire reverse translation |
| `02a7384a` | Move the data-dependent quantifiers out of `translations.py` |
| `fa5fe019` | Move the static quantifier table into the data module |
| `c725fef2` | Delete test-only table and Lua helpers |

| Measure | Before | After |
| --- | ---: | ---: |
| `PyPoE/` | 80,146 | 79,495 |
| `tools/` | 1,178 | 1,178 |
| **Total** | **81,324** | **80,673** |
| PoE 1 layer | 7,548 | 7,542 |
| Suite | 723 passed, 59 skipped | 703 passed, 59 skipped |

| Module | Before | After |
| --- | ---: | ---: |
| `game/simulation/mods.py` | 362 | 40 |
| `wiki/wikitext.py` | 136 | 97 |
| `game/formats/dat.py` | 940 | 925 |
| `game/formats/_passive_graph.py` | 365 | 353 |
| `game/formats/translations.py` | 3,118 | 2,127 |
| `game/formats/translation_quantifiers.py` | — | 748 |
| `wiki/poe1/parser.py` | 482 | 477 |
| `wiki/poe1/lua.py` | 1,093 | 1,092 |
| `wiki/lua_tokens.py` | 46 | 38 |

Deleted: the spawn chance calculator, mod lookup, translation helper, spawn
weight and spawnable mod list (322 production lines and 245 test lines); the
reverse translation result, lookup and every quantifier `reverse_handler` (259
production lines and 25 test lines); `apply_simple_column_map` and its legacy
tuple mapping; `Table.column_iter`, `Table.row_iter`, `DatValue.is_data`,
`DatValue.has_data`, `GraphGroup.point`, `as_format_string` and
`lua_format_value`. No hand-written index build remains outside `dat.py`:
`ensure_index` is the only caller of `build_index`.

### Standing split rule

Split a file only when the parts share no state. Never move code behind a mixin
with one user. `poe1/parser.py` and `poe1/inter_wiki.py` pass this test because
the table and the parser state are separate. The icon block in
`poe1/items.py` fails it because it reads parser state, so it stays in the
class. `translations.py` and `translation_quantifiers.py` pass because all
quantifier data lives in the data module and the parser state stays in
`translations.py`.

### Retired product features, third pass

| Feature | Commit | Why |
| --- | --- | --- |
| Spawn chance simulation API | `7e00f881` | Only `get_mod_translation_file` has a production reader. |
| Reverse translation | `a07b0ffa` | No production reader; the tests were its only caller. |
| Legacy column-map helper | `72d849f6` | No caller; the tuple form existed only for tests. |
| Test-only table and Lua helpers | `c725fef2` | No production reader; only tests called them. |

## Fourth whole-tree pass: PoE 2 and exporters

Date: 2026-12-12, after `f7cd17e2`. This pass looked at the PoE 2 layer and the
local exporters.

| Commit | Change |
| --- | --- |
| `8a95fdab` | Retire the unused page merge path |
| `302c90f0` | Remove repeated PoE 2 table walks |
| `79fc5e3e` | Move PoE 2 item tables into `item_constants.py` |
| `8d1e67ac` | Delete the PoE 2 no-op interwiki helper |
| `48d08279` | Delete the unused PoE 2 page API and edit summaries |

| Measure | Before | After |
| --- | ---: | ---: |
| `PyPoE/` | 79,495 | 79,280 |
| `tools/` | 1,178 | 1,178 |
| **Total** | **80,673** | **80,458** |
| PoE 1 layer | 7,542 | 7,542 |
| PoE 2 layer | 7,931 | 7,525 |
| Suite | 703 passed, 59 skipped | 695 passed, 59 skipped |

| Module | Before | After |
| --- | ---: | ---: |
| `wiki/poe2/items.py` | 972 | 854 |
| `wiki/poe2/item_constants.py` | 771 | 832 |
| `wiki/poe2/parser.py` | 532 | 484 |
| `wiki/poe2/page.py` | 93 | 37 |
| `wiki/poe2/lua.py` | 288 | 286 |

Deleted: `PageMatch`, `PageCandidate.match`, `WikiCondition.match`, the PoE 2
`COPY_KEYS` / `COPY_MATCH` / `COPY_CONDITIONS` merge block and every PoE 2
subclass merge table (211 net lines and 8 test cases); `add_result`,
`WikiPageEntry`, `data_pages`, `wiki_message`, the callable page text, all
`message=` edit summaries and `_MESSAGE` (69 lines); the repeated `MapTiers` and
`GrantedEffectsPerLevel` walks; the mutable belt implicit list; the lazy base
`.it` cache; and the two unused `format_module_group` options. The PoE 2
`make_inter_wiki_links` no-op is gone. Moved: 61 lines of item drop-level,
required-level, inherent-skill and language tables to `item_constants.py`.

### Retired product feature, fourth pass

| Feature | Commit | Why |
| --- | --- | --- |
| Page merge path | `8a95fdab` | No production caller matched an existing page. `PageResult` always rendered fresh, so the merge rules were test-only. |

## Out of scope

- The Qt UI and `legacy_ui`: already removed by `5ba1c154`.
- The 1.0 export artifacts: not in the repository.
- Gem data shape and assets: parked.
- The four generated schema modules: data, not logic.
