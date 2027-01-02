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

Run after the round 16 stop-items and stat-render work:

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
| Change (round 16 vs 15) | +405 (+1.0%) | +158 (+1.1%) | +563 (+1.0%) | +6,391 (+1.3%) |

The round 15 row documents the typed views, schema-index parser and header
bridge; data rows dropped by 6,642 and three old TSV files were deleted. The
round 16 row adds the SchemaStore service, publish skeleton and stat data files;
the `100k` token goal is not met yet.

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

Old binary: `/tmp/r16base/blood/pypoe_blood`, built in a detached worktree at
round 16 baseline `3014419ff`. New binary: `blood/pypoe_blood` built at this
round. Run from the repository root with the golden `LD_LIBRARY_PATH`. Pairs
alternate old/new order on the same machine; shared-VM wall jitter is about 5-10%.
Medians are 3-21 runs per side (21 for the two shortest routes, 11 for the
medium routes, 9 for item/mod/passive, 3 for gem inspect).

| Real-data route | Old wall (ms) | New wall (ms) | Change |
|---|---:|---:|---:|
| `table export --game 1 ... ItemClasses` (21 runs) | 55 | 56 | +2% |
| `mod export --game 1 ... --id Strength1` (9 runs) | 338 | 331 | -2% |
| `item export --game 1 ... --filter-id Fireball` (9 runs) | 396 | 394 | -1% |
| `passive export --game 2 ... --id attributes1` (11 runs) | 515 | 501 | -3% |
| `mod export --game 2 ... --id Strength1` (11 runs) | 394 | 371 | -6% |
| `gem find --game 2 ... Fire` (11 runs) | 97 | 85 | -12% |
| `gem inspect --game 2 ... Fireball` (3 runs) | 385 | 382 | -1% |
| `module export tags ...` (21 runs) | 64 | 65 | +2% |

Short routes are at the 1-2 ms timer resolution; the two +1 ms pairs are within
shared-VM jitter. No measured route is materially slower, and the long gem/mod
routes improve.

## Needs from Fábio

- Give the push token `workflow` scope so `.github/workflows/pr.yml` can call
  `tools/blood/ci.sh golden` instead of its current `parity` alias.
- Confirm the next round order: item, mod, quantifier, skill, CLI merge and
  tests-as-data; the remaining table mapped-byte borrow still needs a 0.0.30
  way to return a view field without the four documented copy wrappers.
- The code size is at 515,131 tokens after round 16; the `100k` goal still
  needs larger cuts in later rounds.
