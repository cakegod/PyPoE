# Blood port report

Branch: `refactor/blood`.
Blood toolchain: `0.0.30 (#b47e811c)`, Clang `18.1.3 (1ubuntu1)` and lld 18,
unpacked without root under `.cache/blood-toolchain/` by
`tools/blood/setup-toolchain.sh`. `tools/blood/build-ffi.sh` builds the FFI
archives/plugin from source after that setup.

The repository now contains only the native Blood implementation. The former
reference implementation tree and the Python implementation are gone; stored
golden CLI outputs under `blood/data/tests/golden/` are the parity oracle.

## Verification block

Run after the round 17 item projector work:

| Command | Result |
|---|---|
| `tools/blood/blood check --all-errors` | `ok: check` |
| `cd blood && ../tools/blood/blood check --all-errors` | `ok: check` |
| `cd blood && ../tools/blood/blood lint --format=compact` | `ok: 0 lint findings` |
| `cd blood && ../tools/blood/blood test` | `596/596` pass, `0` failed |
| `cd blood && ../tools/blood/blood build --release` | `ok: built pypoe_blood.main -> pypoe_blood` |
| `tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood` | `golden: verified 94/94 cases, 0 failures` |
| `tools/blood/ci.sh all` | check, test, lint, release build and golden verify |

`blood/blood-lint.json` is unchanged, the toolchain version string is still
`0.0.30`, there are no tracked `.py` files, and no Goose references remain
outside game text in the golden data. `tools/blood/schema-check` reports
`2511 layouts (999 PoE 1 + 1312 PoE 2 base + 200 overrides), 1699 unique header
records, 3392553 arena bytes`; mutating a copied header byte makes it fail loud.
`tools/blood/schema-gen` reproduces `headers.bin` and `table-index.tsv`
byte-for-byte.

## Golden oracle

- `blood/data/tests/golden/fixture/` stores outputs for the synthetic fixture
  suite: every CLI route, help, completions, config flows, exports and errors.
- `blood/data/tests/golden/real/` stores outputs for the real-data routes:
  table export/catalog, item/mod/passive/gem discovery and exports, batch
  export including `pages.stream`, and related catalog files.
- `tools/blood/toolkit/golden.blood` captures and verifies stdout, stderr, exit
  codes and watched output files. Reports compare with timing keys ignored.
- 94 cases total: 54 fixture and 40 real-data. The golden tree is data (about
  348 MB) and is excluded from code counts.

## Changed in round 15

- Real tokenizer: `tools/blood/count-tokens` runs the Blood lexer in
  `tools/blood/toolkit/count_tokens.blood` over tracked `blood/**/*.blood` files.
- Schema source: `tables.tsv` and `schema-keys.tsv` merged into the delta-shaped
  `table-index.tsv` (2,512 rows: game/version/table/key/file_path/ext/row_width/
  column_offset); sparse `field-rules.tsv` (9,965 rows) replaces
  `schema-rules.tsv`; `LEGEND.md` explains every column. Data rows fall from
  21,630 to 14,988 (schema unchanged at 2,511).
- Headers: single-variant `headers.bin` (`HPH1`) with one shared string arena
  (1,699 unique header + virtual-header records, 3,392,553 arena bytes; 3.4 MB
  replacing 1.2 MB of duplicated variants). The native store in
  `blood/ffi/pypoe_codec.cpp` loads the arena once per process; `table_json`
  renders all four header styles from the canonical compact strings.
- Engine: catalog/schema-key readers use `table-index.tsv`; `Reader.peek_int`
  and `Reader.decode` read scalar cells directly with `game.cell_int` (no
  per-cell `Vec` copy); typed `Item`, `Mod`, `Gem`, `Passive` and
  `StatDescription` row views added in `blood/game/views.blood`.
- Tools: `tools/blood/schema-gen`, `tools/blood/schema-check` and
  `tools/blood/count-tokens` committed; `tools/blood/README.md` documents them.
- Not completed (readability/contract stop): list cells still return a copied
  `Cells` slice and tables still own loaded bytes instead of a mapped borrow;
  schema layouts are cached per `SchemaCache` per command rather than in a
  process global (Blood has no mutable globals); one shared projection/publish
  skeleton for both the atomic `TableIo` exporter and gem review export was not
  forced because their overwrite/error contracts differ. These stay for a
  later round without changing golden error text.

## Changed in round 16

- List cells: `game.Cells` now holds a borrowed `[u8]` view (`data`) plus an
  optional owned fallback (`owned`); `cells()`, `list()`, `integer()`, `number()`
  and equality read through `cells_bytes` so ordinary list reads no longer copy.
  Tables still own their loaded bytes: a borrowed `Table` failed 0.0.30 view
  field/clone/Reader/BIR rules across about 18 caller errors, so the owned copy
  stayed. Four wrapper returns cannot return the view under 0.0.30
  `BIR BorrowedReturn` and copy into `owned` with comments:
  `cli.cs_list_values`, `cli.cs_table_list`, `maps_batch.table_list_at`,
  `gems.gem_table_list`.
- Schema cache: process service `game.SchemaStore` (`SchemaStore.Live` layer)
  parses `schema.tsv` once into typed rows and owns it behind a lock; registered
  in `blood/main.blood`. `schema()` / `schema_columns()` / `catalog()` and
  `detect_build()` (new `versions()` method) use it. Deleted `SchemaCache`,
  `schema_cached`, `each_layout`, `GemData.schemas` and the duplicate
  `schema.tsv` scan in `detect_build`; tests provide `SchemaStore.Live`.
- Publish skeleton: new `publish/publish.blood` has the shared collect, render,
  write-atomically and report flow with typed `PublishContract.TableExport` /
  `.GemReview` policies. The table exporter uses it for JSON/stdout and the
  `TableIo` Parquet stage; the gem review export uses it for pages plus
  `gems.json`. Overwrite and error text stay contract-specific, with no flag
  soup.
- Stat render area: CSD file order moved to `data/stat-descriptions.tsv` and
  default lookup tables to `data/stat-lookup-tables.tsv` (columns documented in
  `data/LEGEND.md`); duplicate `stat_lookups.tsv` parsing and choice-family keys
  became `stat_lookup_rows()` / `choice_family_keys()`. `quantifiers.blood` uses
  shared `cs_table_text` / `cs_table_int` / `cs_text_at` / `cs_table_list` /
  `cs_parse_i64` instead of private `q_table_*` / `q_list_values` helpers.
  `render_csd_stats` and `quality_stats_fields` reuse `sl_load_book`, and a dead
  statement in `csd_add` was removed. Conditions and behavior stay typed Blood.
  The 94 existing golden cases cover the touched render paths through item, mod,
  passive, skill and gem exports; no standalone stat-render CLI route exists, so
  no duplicate cases were added.

## Changed in round 17

- Token map: added `tools/blood/token-map` (POSIX sh/awk, Blood tokenizer, no
  Python) and committed its generated `tools/blood/token-map.md`; the map below
  is from that file at `78b628758`. It is the baseline map for later rounds.
- Item data and loaders: fixed table groups moved to
  `blood/data/item-loader-tables.tsv` (`components`, `grants`, `outcomes`,
  `charms`, `soulcores`, `currency1`, `identity1`; columns in
  `blood/data/LEGEND.md`). Loaders use the shared `ci_tables_for` /
  `ci_table_names` / `ci_tables_source` helpers; `inherent-classes.tsv` is now
  read instead of an inline class array. `ci_load_source` calls shared
  `cs_open_bulk_source`; `cs_decode_bulk_own` was added so an owned blob is
  decoded without the extra `Table` copy that caused a 25-40 ms item export
  regression in the first measurement.
- Shared calls and dead helpers: removed the item-only forwards `ci_out`,
  `ci_usage`, `ci_has`, `ci_opt`, `ci_vals`, `ci_local_path`, `ci_col`,
  `ci_linked`, `ci_text`, `ci_list`; callers use shared `cs_*` directly
  (`wiki_ascendancy.blood` included). Removed `currency_cell`, `currency_text`,
  `titles_text`, `components_reference`, `review_field_value`, `review_is_digit`,
  `soulcore_values` and the dead `outcome_existing_description`; callers use
  `cs_table_ref` / `cs_table_text`, `gem_value`, `gem_is_digit` and
  `set_item_field`. `ci_add_field` now delegates to `set_item_field`; `outcome_row`
  returns a `(row, error)` pair instead of five repeated try/catch blocks.
- Item pipeline: merged `ci_def_paths` and `ci_all_def_paths`; the initial
  sibling loop and `ci_item_row_skip` share `ci_row_hidden` with a guard so
  common rows skip the helper call. Removed the dead cache fields
  `ItemComponents.bytes/columns`, `ItemWaystones.bytes/columns`,
  `ItemGrants.bytes/columns`, `ItemOutcomes.bytes/columns/descriptions`,
  `ItemCurrency1.links_ready/bytes/columns`, `ItemCharms.bytes`,
  `ItemIdentity1.bytes`, `ItemSoulcores.text` and `CiItemBuild.game`.
- Goldens and tests: output is byte-identical; the 94 existing golden cases
  (fixture and real item/mod/passive/skill/gem exports, including fixture
  `item export --all` and real PoE 1/PoE 2 item exports) pass unchanged, and the
  existing currency/waystone unit test covers the currency stack path. No new
  golden case was needed because no new route or output shape was added.
- Stays and why: `item_history.blood` (removal phrases, reintro markers, tag,
  span and version rules), `item_review.blood` capability/prefix/range rules,
  `item_titles.blood` article/`=`/`-`/PantheonSoul/Tincture/QuestItem branches
  and `item_components.blood` per-row predicates stay typed Blood because
  moving them to data would make conditions harder to trace than the Python
  original. The per-row fixed field-order rank table also stays typed Blood:
  preloading it would add data plumbing without a clear net cut. A new
  `ItemRow` wrapper view was not added; the area already has one pipeline
  (`ci_item_row` / `CiItemBuild`) and a wrapper over hundreds of differing fields
  would add tokens and indirection rather than shrink. The shared publish
  skeleton from round 16 is already the item export publish path.

## Changed in round 18

Job 1 (tests as data) moved inline expected output into the shared
`blood/data/tests/golden/` tree. One helper in
`blood/test_support/test_data_tests.blood` (`expect_golden`, `fixture_bytes`,
`fixture_table`, `fixture_open`) loads expected text and fixtures, compares
exactly, and reports the path and first differing byte on failure. Fifteen
duplicate or route-redundant test files were deleted (the list is the `D` rows
of the round 18 commit), test fixture builders were replaced by golden
fixtures or `fixture_table`, and four MemFs-only suites stay on inline
assertions because `std.sys.MemFs` cannot read the golden tree.

- Test tokens: 136,091 -> 95,259 (-40,832, -30.00%), meeting the 30% test target.
- Production tokens: 377,888 -> 374,004 (-3,884, -1.03%).
- Total after job 1: 473,147 tokens. Total after job 2: 469,263 tokens.
- Total cut this round: 44,716 tokens (target 30,000).

Job 2 (render/catalog family) collapsed `catalog/builder`, `catalog/catalog`,
`areas/exporter` and the area CLI drivers onto the shared publish/catalog
helpers and one walk where the behavior matched. The remaining 15,000-token
production target was not reached: after the shared helpers, the remaining
projection, layout, Lua/JSON formatting and publish error handling are distinct
byte-identical behavior. Cutting the remaining 11,116 production tokens would
have required changing public behavior or deleting live routes, so the job
stops here and records the shortfall. All 94 existing golden cases stay and
verify byte-identically; batch export and catalog output are unchanged.


## Token map (round 17)

Generated file: `tools/blood/token-map.md` (run `tools/blood/token-map` to refresh).
Tokens by folder under `blood/` at `78b628758`:

| Folder | Prod files | Prod lines | Prod tokens | Test files | Test lines | Test tokens | Total files | Total lines | Total tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `blood/cli` | 93 | 18667 | 175330 | 74 | 6589 | 62569 | 167 | 25256 | 237899 |
| `blood/gems` | 18 | 5189 | 51974 | 3 | 940 | 11114 | 21 | 6129 | 63088 |
| `blood/game` | 13 | 3461 | 31893 | 14 | 1725 | 16653 | 27 | 5186 | 48546 |
| `blood/formats` | 9 | 1850 | 16149 | 12 | 1260 | 10515 | 21 | 3110 | 26664 |
| `blood/profiling` | 22 | 1946 | 19358 | 20 | 683 | 6507 | 42 | 2629 | 25865 |
| `blood/catalog` | 2 | 1605 | 14295 | 2 | 257 | 2423 | 4 | 1862 | 16718 |
| `blood/tables` | 3 | 1260 | 10763 | 2 | 517 | 4788 | 5 | 1777 | 15551 |
| `blood/bench` | 13 | 1492 | 12498 | 1 | 284 | 2950 | 14 | 1776 | 15448 |
| `blood/knowledge` | 9 | 1071 | 10658 | 4 | 283 | 2401 | 13 | 1354 | 13059 |
| `blood/storage` | 5 | 885 | 8541 | 3 | 398 | 3454 | 8 | 1283 | 11995 |
| `blood/areas` | 1 | 772 | 7278 | 1 | 86 | 863 | 2 | 858 | 8141 |
| `blood/passives` | 5 | 517 | 4695 | 5 | 368 | 3291 | 10 | 885 | 7986 |
| `blood/source` | 1 | 659 | 5258 | 1 | 197 | 1604 | 2 | 856 | 6862 |
| `blood/monsters` | 1 | 313 | 2546 | 3 | 167 | 2136 | 4 | 480 | 4682 |
| `blood/modifiers` | 3 | 308 | 2418 | 3 | 193 | 1642 | 6 | 501 | 4060 |
| `blood/incursion` | 2 | 146 | 1186 | 2 | 91 | 875 | 4 | 237 | 2061 |
| `blood/maps` | 3 | 162 | 1137 | 3 | 114 | 800 | 6 | 276 | 1937 |
| `blood/selection` | 1 | 58 | 404 | 1 | 115 | 1092 | 2 | 173 | 1496 |
| `blood/publish` | 1 | 147 | 985 | 0 | 0 | 0 | 1 | 147 | 985 |
| `blood/support` | 1 | 32 | 266 | 1 | 37 | 414 | 2 | 69 | 680 |
| `blood` | 2 | 41 | 256 | 0 | 0 | 0 | 2 | 41 | 256 |

15 largest production files:

| Rank | File | Lines | Tokens |
|---:|---|---:|---:|
| 1 | `blood/cli/items/ci_item_projection.blood` | 854 | 10043 |
| 2 | `blood/areas/exporter.blood` | 772 | 7278 |
| 3 | `blood/catalog/builder.blood` | 769 | 7152 |
| 4 | `blood/catalog/catalog.blood` | 836 | 7143 |
| 5 | `blood/gems/sections.blood` | 622 | 6917 |
| 6 | `blood/tables/tables.blood` | 721 | 6540 |
| 7 | `blood/game/game.blood` | 561 | 6160 |
| 8 | `blood/cli/skills/cli_skill.blood` | 596 | 6125 |
| 9 | `blood/cli/render/stat_render.blood` | 519 | 5945 |
| 10 | `blood/cli/mods_passives/cmp_mod_export.blood` | 468 | 5519 |
| 11 | `blood/formats/keyvalues.blood` | 637 | 5492 |
| 12 | `blood/cli/maps_batch/modules_families.blood` | 566 | 5400 |
| 13 | `blood/cli/maps_batch/batch_families.blood` | 449 | 5380 |
| 14 | `blood/source/source.blood` | 659 | 5258 |
| 15 | `blood/gems/stats.blood` | 494 | 4855 |

10 largest test files:

| Rank | File | Lines | Tokens |
|---:|---|---:|---:|
| 1 | `blood/gems/gem_pipeline_tests.blood` | 644 | 8597 |
| 2 | `blood/cli/mods_passives/cli_mod_passive_tests.blood` | 581 | 5783 |
| 3 | `blood/cli/maps_batch/batch_families_tests.blood` | 406 | 4941 |
| 4 | `blood/cli/core/route_driver_tests.blood` | 393 | 4889 |
| 5 | `blood/game/reader_tests.blood` | 411 | 4268 |
| 6 | `blood/cli/items/cli_item_tests.blood` | 369 | 3589 |
| 7 | `blood/cli/maps_batch/cli_map_module_batch_tests.blood` | 346 | 3492 |
| 8 | `blood/tables/tables_tests.blood` | 322 | 3188 |
| 9 | `blood/game/game_tests.blood` | 308 | 2978 |
| 10 | `blood/bench/bench_tests.blood` | 284 | 2950 |

## Removed in round 14

- Modules: `blood/browser`, `blood/patch_report`, `blood/maintainer` and their
  tests.
- Cold features: release packaging (`release/client.blood`, `release/release.blood`
  and packaging-only catalog validation), `schema generate`, and the TUI route.
  The `module export`/wiki and `batch export` paths remain because they are
  live. The live catalog builder/catalog code remains and moved from
  `blood/release/` to `blood/catalog/`.
- Reference implementation: the reference tree, reference-only tools, documents
  and CI steps.
- Build output: `.cache/blood-toolchain/ffi/sysroot/` now carries all FFI
  headers and libraries; no reference sysroot is needed.

## Size and token counts

Method (round 15 onward): `tools/blood/count-tokens` counts lexer tokens over
tracked `blood/**/*.blood` files, split into production (non-test) and test files
(`*_tests.blood`). Data, golden outputs, fixtures, generated build output and
`tools/blood` are excluded. The round 14 row keeps its historical `lines x 10`
estimate; the round 15 row is the real lexer measurement required from now on.

| Scope | Production lines | Test lines | Total lines | Tokens |
|---|---:|---:|---:|---:|
| Baseline round 14 (`627c04a3f`) | 40,116 (206 files) | 14,151 (154 files) | 54,267 | 507,350 |
| Round 15 (`refactor/blood`) | 40,292 (206 files) | 14,151 (154 files) | 54,443 | 508,740 |
| Round 16 (`refactor/blood`) | 40,697 (208 files) | 14,309 (155 files) | 55,006 | 515,131 |
| Round 17 (`78b628758`) | 40,581 (208 files) | 14,304 (155 files) | 54,885 | 513,979 |
| Round 18 (`refactor/blood`) | 39,787 (208 files) | 10,844 (141 files) | 50,631 | 469,263 |
| Change (round 18 vs 17) | -794 (-2.0%) | -3,460 (-24.2%) | -4,254 (-7.8%) | -44,716 (-8.7%) |
| Change (round 16 vs 15) | +405 (+1.0%) | +158 (+1.1%) | +563 (+1.0%) | +6,391 (+1.3%) |
| Change (round 17 vs 16) | -116 (-0.3%) | -5 (-0.03%) | -121 (-0.2%) | -1,152 (-0.2%) |

The round 15 row documents the typed views, schema-index parser and header
bridge; data rows dropped by 6,642 and three old TSV files were deleted. The
round 16 row adds the SchemaStore service, publish skeleton and stat data files;
the round 17 row is the first net cut after those two increases. The `100k`
token goal is not met yet.

## Tree before and after

Before (`5b04e0dc`):

```
blood/
  areas bench browser data ffi formats game gems incursion knowledge
  maintainer maps modifiers monsters passives patch_report profiling
  release root selection source storage support tables
```

After (`d2e65494a`):

```
blood/
  areas bench catalog data ffi formats game gems incursion knowledge
  maps modifiers monsters passives profiling selection source storage
  support tables
  cli/
    areas core gems items maps_batch mods_passives render shared skills
    table.blood table_cli_tests.blood
```

Moves: deleted `browser`, `patch_report` and `maintainer`; renamed the surviving
catalog code from `release/` to `catalog/` (namespace `pypoe_blood.catalog`);
split the old 177-file `blood/root/` CLI dump into `blood/cli/<domain>/`;
moved non-CLI tests next to their domains (`game`, `storage`, `gems`, `formats`);
renamed `pypoe_blood.root` to `pypoe_blood.cli` and `RootError` to `CliError`;
moved the top-level table CLI to `blood/cli/table.blood` with `run_table`.

## Paired timings

Old binary: `/tmp/r17base/blood/pypoe_blood`, built in a detached worktree at
round 17 baseline `65aacf38f`. New binary: `blood/pypoe_blood` built at this
round (`78b628758`). Run from the repository root with the golden
`LD_LIBRARY_PATH`. Pairs alternate old/new order on the same machine; the shared
VM was noisy this round (old-vs-old medians varied by up to 10%), so the final
medians were taken with both binaries pinned to one CPU. Values below are 21
alternating runs per side; the table route was confirmed with 41 runs (70/70 ms)
and item PoE 2 with a 21-run rerun (517/510 ms).

| Real-data route | Old wall (ms) | New wall (ms) | Change |
|---|---:|---:|---:|
| `table export --game 1 ... ItemClasses` (41 runs) | 70 | 70 | 0% |
| `mod export --game 1 ... --id Strength1` (21 runs) | 449 | 409 | -9% |
| `item export --game 1 ... --filter-id SkillGemFireball` (21 runs) | 490 | 491 | 0% |
| `item export --game 2 ... --filter-id Fireball` (21 runs) | 517 | 510 | -1% |
| `passive export --game 2 ... --id attributes1` (21 runs) | 729 | 727 | 0% |
| `mod export --game 2 ... --id Strength1` (21 runs) | 517 | 503 | -3% |
| `gem find --game 2 ... Fire` (21 runs) | 101 | 100 | -1% |
| `gem inspect --game 2 ... Fireball` (21 runs) | 547 | 549 | 0% |
| `module export tags ...` (21 runs) | 93 | 92 | -1% |

The item route improves or stays equal after the guarded row predicate; the
guard also removed the per-row helper overhead that initially cost up to 40 ms.
Short routes are at the 1-2 ms timer resolution, and no measured route is slower
beyond shared-VM jitter.

## Paired timings (round 18)

Old binary: `/tmp/r17_old_bin` (round 17 baseline `6630839d6`). New binary:
`blood/pypoe_blood` built at this round. Both run from the repository root with
the golden `LD_LIBRARY_PATH` and are pinned to CPU 2; old/new order alternates.
Values are medians in milliseconds.

| Real-data route | Runs | Old wall (ms) | New wall (ms) | Change |
|---|---:|---:|---:|---:|
| `table export --game 1 ... ItemClasses` | 7 | 66 | 66 | 0% |
| `mod export --game 1 ... --id Strength1` | 7 | 325 | 301 | -7% |
| `item export --game 1 ... --filter-id SkillGemFireball` | 41 | 416 | 410 | -1% |
| `item export --game 2 ... --filter-id Fireball` | 21 | 487 | 477 | -2% |
| `passive export --game 2 ... --id attributes1` | 7 | 681 | 624 | -8% |
| `mod export --game 2 ... --id Strength1` | 7 | 442 | 430 | -3% |
| `gem find --game 2 ... Fire` | 21 | 94 | 94 | 0% |
| `gem inspect --game 2 ... Fireball` | 5 | 411 | 410 | 0% |
| `module export tags ...` | 21 | 91 | 90 | -1% |

All measured routes are equal or faster after the round 18 changes.

## Needs from Fábio

- Give the push token `workflow` scope so `.github/workflows/pr.yml` can call
  `tools/blood/ci.sh golden` instead of its current `parity` alias.
- Confirm the next round order: mod area, quantifier, skill, CLI merge and
  tests-as-data; the remaining table mapped-byte borrow still needs a 0.0.30
  way to return a view field without the four documented copy wrappers.
- The code size is at 513,979 tokens after round 17 (-1,152); the token map is
  committed and the `100k` goal still needs larger cuts in later rounds.

## Changed in round 19

Job 1 extended `tools/blood/schema-gen` to generate and check one Blood
row-accessor file per domain area from `blood/data/row-views.tsv`. The manifest
has 27 tables and 96 scalar/list fields; a field suffix `:o` emits an optional
read and `:s` emits a setter. Generated output is 5 files, 908 lines and 6,828
tokens: `areas.blood` 378, `game.blood` 2,275, `gems.blood` 1,996,
`items.blood` 289 and `maps.blood` 1,890. The shared hand-written table engine
is `blood/game/table_fields.blood` (1,065 tokens). The generator emits row
wrappers, typed reads, optional reads, setters, list fields and scalar field
emitters; it emits no behavior rule. `_emit_fields` exists for every manifest
table but no migrated projection loop maps every field 1:1 without renaming,
quoting or condition rules, so those loops stay typed Blood. Game views,
catalog lookup, item components, area export and map batch reads now use the
generated row layer. Existing handwritten table-read copies replaced by the
generated accessors were removed.

Job 2 moved gem field-order and table-plan tables to
`blood/data/gem-field-order.tsv` and `blood/data/gem-table-specs.tsv`, with
columns documented in `blood/data/LEGEND.md`. The pure gem callers and tests do
not have the `std.sys.Fs` capability, so `gem_core.blood` and `tables.blood`
keep marked const mirrors of those two TSVs; they must stay in sync. Gem
section and review reads use generated gem row accessors and the shared
`field_*` engine. The review/export path remains on the existing shared
`pypoe_blood.publish.publish_pages` skeleton; no second publish path was added.
Dead gem fields removed with the migration: `GemResources.index`,
`GemTableRequest.layout`, `GemAudit.strings`, `GemAudit.numbers`,
`GemBatch.bytes/cells/strings`, `ArticleResult.after`. Goldens and gem JSON
stay byte-identical.

Additional removal (separate commit `d2d6711a3`): `blood/bench`,
`blood/profiling` and `blood/knowledge` had no calls from the shipped CLI or
production code. Only 27 test files (including two CLI tests) reached them.
Removing the three directories and those two CLI tests deleted 45 production
files (44 `.blood` plus `inspector.html`) and 27 test files. The test count
moved from 541 to 469; all 469 pass and all 94 goldens pass.

Token checkpoints (hand-written production / generated / test / total):

| Checkpoint | Hand-written production | Generated | Test | Total |
|---|---:|---:|---:|---:|
| Start (`114de8d49`) | 374,004 (208 files) | 0 | 95,259 (141 files) | 469,263 |
| After Job 1 (`37ecf8ea3`) | 374,426 | 6,828 (5 files) | 95,259 | 476,513 |
| After Job 2 (`726da4e5f`) | 373,926 | 6,828 | 95,259 | 476,013 |
| After module removal (`d2d6711a3`) | 331,412 (165 files) | 6,828 | 84,091 (114 files) | 422,331 |

Job 1 adds the generated layer and shared engine, so total and hand-written
production rise until later jobs and the module removal pay them back. Final
cuts from the start:

- Hand-written production: 374,004 -> 331,412, cut 42,592 (-11.39%).
- Generated: +6,828.
- Production including generated: 374,004 -> 338,240, cut 35,764 (-9.56%).
- Test: 95,259 -> 84,091, cut 11,168 (-11.72%).
- Total: 469,263 -> 422,331, cut 46,932 (-10.00%).
- Gap to the 100k total goal: 322,331 tokens (hand-written production gap:
  231,412; production including generated gap: 238,240).

Checks: `tools/blood/schema-check` ok (2,511 layouts, 1,699 header records);
root and `blood` checks ok; `blood` lint 0 findings with
`blood/blood-lint.json` unchanged; release build ok; tests 469/469; golden
verification 94/94.

## Paired timings (round 19)

Old binary: `/tmp/r19_old_bin`, built in a detached worktree at
`114de8d49`. New binary: `blood/pypoe_blood` built at this round. Both are
pinned to CPU 2 with alternating old/new order and the golden `LD_LIBRARY_PATH`;
values are medians in milliseconds. The shared VM was noisy, so routes with
initial variation were rerun at the listed run count.

| Real-data route | Runs | Old wall (ms) | New wall (ms) | Change |
|---|---:|---:|---:|---:|
| `table export --game 1 ... ItemClasses` | 15 | 81 | 80 | -1% |
| `mod export --game 1 ... --id Strength1` | 11 | 398 | 384 | -4% |
| `item export --game 1 ... --filter-id SkillGemFireball` | 21 | 469 | 453 | -3% |
| `item export --game 2 ... --filter-id Fireball` | 41 | 539 | 512 | -5% |
| `passive export --game 2 ... --id attributes1` | 11 | 681 | 639 | -6% |
| `mod export --game 2 ... --id Strength1` | 11 | 468 | 463 | -1% |
| `gem find --game 2 ... Fire` | 81 | 108 | 102 | -6% |
| `gem inspect --game 2 ... Fireball` | 7 | 482 | 482 | 0% |
| `module export tags ...` | 15 | 83 | 83 | 0% |

All listed medians are equal or faster after the round 19 changes.
