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

Run after the round 15 schema engine work:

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
| Change | +176 (+0.4%) | 0 (0%) | +176 (+0.3%) | +1,390 (+0.3%) |

The small code-token rise is the typed views, schema-index parser and header
bridge added this round; data rows dropped by 6,642 and three old TSV files
were deleted. The `100k` token goal is not met yet.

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

Old binary: `/tmp/pypoe_blood_r14_before` (captured at `627c04a3f`), run from an
old-schema copy at `/tmp/r14/pypoe` with the old `tables.tsv`/`headers.bin` so
it can read the same game data. New binary: `blood/pypoe_blood` built at this
round. Run from the repository root with the golden `LD_LIBRARY_PATH`. Pairs
alternate old/new order on the same machine; shared-VM wall jitter is about 5-10%.
Medians are three runs per side unless noted.

| Real-data route | Old wall (ms) | New wall (ms) | Change | Old CPU (ms) | New CPU (ms) |
|---|---:|---:|---:|---:|---:|
| `table find --game 1` | 4 | 4 | 0% | 2 | 2 |
| `table export --game 1 ... ItemClasses` | 6 | 7 | +17% | 2 | 3 |
| `mod export --game 1 ... --id Strength1` | 377 | 350 | -7% | 233 | 252 |
| `item export --game 1 ... --filter-id Fireball` | 456 | 411 | -10% | 391 | 345 |
| `passive export --game 2 ... --id attributes1` | 608 | 588 | -3% | 507 | 480 |
| `gem find --game 2 ... Fire` | 97 | 89 | -8% | 81 | 73 |
| `gem inspect --game 2 ... Fireball` (6 runs) | 442 | 444 | 0% | 263.5 | 266 |
| `module export tags ...` (6 runs) | 64 | 64 | 0% | 57 | 57 |
| `table catalog --game 2 ...` | 3,564 | 3,416 | -4% | 2,701 | 2,630 |
| `batch export --game 2 ...` | 14,475 | 14,900 | +3% | 12,191 | 12,466 |

Short routes are at the 1 ms timer resolution; user CPU for `mod export` and the
`batch export` wall/CPU pair sit within shared-VM jitter (the batch loop was
rebuilt once and re-measured). No hot route shows a material regression.

## Needs from Fábio

- Give the push token `workflow` scope so `.github/workflows/pr.yml` can call
  `tools/blood/ci.sh golden` instead of its current `parity` alias.
- Confirm the next round should finish the three stopped items above
  (list-cell/mapped-file borrow, process-wide parsed schema cache, shared
  projection/publish skeleton) before touching projector areas.
- The 100k path is at 508,740 tokens after this engine round; semantic
  compression still needs larger cuts in later rounds.
