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

Run after the round 14 restructure (`d2e65494a`):

| Command | Result |
|---|---|
| `tools/blood/blood check --all-errors` | `ok: check` |
| `cd blood && ../tools/blood/blood check --all-errors` | `ok: check` |
| `cd blood && ../tools/blood/blood lint --format=compact` | `ok: 0 lint findings` |
| `cd blood && ../tools/blood/blood test` | `591/591` pass, `0` failed |
| `cd blood && ../tools/blood/blood build --release` | `ok: built pypoe_blood.main -> pypoe_blood` |
| `tools/blood/blood run blood_tools.golden.main -- --verify --blood blood/pypoe_blood` | `golden: verified 94/94 cases, 0 failures` |
| `tools/blood/ci.sh all` | check, test, lint, release build and golden verify |

`blood/blood-lint.json` is unchanged, the version string is still `2.0.0`,
there are no tracked `.py` files, and no Goose references remain outside game
text in the golden data.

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

Method: line counts from tracked `blood/**/*.blood` files, split into production
(non-test) and test files (`*_tests.blood`). Token figures use the same
`lines x 10` estimate as the previous report (~640k for 63,901 lines). Data,
golden outputs, fixtures, generated build output and `tools/blood` are excluded.

| Scope | Production lines | Test lines | Total lines | Estimated tokens |
|---|---:|---:|---:|---:|
| Before (`5b04e0dc`) | 47,533 (248 files) | 16,368 (189 files) | 63,901 | 639,010 |
| After (`d2e65494a`) | 40,116 (206 files) | 14,151 (154 files) | 54,267 | 542,670 |
| Change | -6,867 (-14.4%) | -2,217 (-13.5%) | -9,634 (-15.1%) | -96,340 (-15.1%) |

The `100k` token goal is not met yet: ~543k estimated tokens remain. Future
rounds need larger semantic cuts.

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

Old binary: `/tmp/pypoe_blood_r14_before` (captured at `5b04e0dc`).
New binary: `blood/pypoe_blood` built at `d2e65494a`. Run from the repository
root with the golden `LD_LIBRARY_PATH`. Pairs alternate old/new order on the
same machine; shared-VM wall jitter is about 5-10%.

| Real-data route | Old (ms) | New (ms) | Change |
|---|---:|---:|---:|
| `table find --game 1` | 4 | 4 | 0% |
| `table export --game 1 ... ItemClasses` | 78 | 65 | -17% |
| `mod export --game 1 ... --id Strength1` | 366 | 360 | -2% |
| `item export --game 1 ... --filter-id Fireball` | 441 | 428 | -3% |
| `passive export --game 2 ... --id attributes1` | 629 | 623 | -1% |
| `gem find --game 2 ... Fire` | 103 | 91 | -12% |
| `gem inspect --game 2 ... Fireball` | 511 | 513 | +0.4% |
| `module export tags ...` | 90 | 80 | -11% |
| `table catalog --game 2 ...` | 4,794 | 4,587 | -4% |
| `batch export --game 2 ...` | 22,441 | 21,041 | -6% |

User CPU medians for the CPU-timed pairs confirm parity: `mod export` 0.266s
vs 0.261s, `item export` 0.365s vs 0.366s, `passive export` 0.525s vs 0.527s,
`gem inspect` 0.330s vs 0.321s, `table catalog` 3.589s vs 3.455s, `batch
export` 18.97s vs 17.93s. No hot route regressed beyond measurement noise.

## Needs from Fábio

- Give the push token `workflow` scope so `.github/workflows/pr.yml` can call
  `tools/blood/ci.sh golden` instead of its current `parity` alias.
- Confirm that semantic compression should continue next round alongside the
  schema engine work, given ~543k estimated tokens remaining.
