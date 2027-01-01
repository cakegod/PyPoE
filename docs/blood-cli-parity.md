# Blood CLI route parity evidence

Compared the Blood CLI (`blood/pypoe_blood`) built with Blood `0.0.30` against
the real Goose CLI (`.cache/goose/pypoe`) on the checked-in fixtures and on
temporary working directories, away from the repository root.

## Verified matches

- `blood check --all-errors` on `0.0.30`: `ok: check`; `blood test`: **680
  passed**, 0 failed, 0 refused; `blood lint --format=compact`: exit 0 with **0
  findings**; release build succeeds.
- `tools/blood/blood run blood_tools.mapping.main -- --check`: **148/148**
  Goose test suites mapped to Blood tests, 0 missing.
- `tools/blood/blood run blood_tools.parity.main`: `RESULT PASS` (9 table
  export option sets, 4 table find cases, `--help`; the `/missing` case
  compares Blood against Goose directly and matches).
- `tools/blood/blood run blood_tools.compare_goose.main -- --write docs/blood-goose-parity.md`:
  PASS on all export and find cases.
- `tools/blood/blood run blood_tools.differential.main -- --write docs/blood-differential.md`:
  **41 cases, Blood = Goose on 39, Blood != Goose on 2** (both Goose CLI
  parser bugs, details below and in `docs/blood-differential.md`).
- `tools/blood/blood run blood_tools.differential_real.main`:
  **33 real-data cases, Blood = Goose 33/33, 0 differences**
  (`docs/blood-real-differential.md`).
- CLI from a temporary cwd: `--version`, `--help`, `config show/get/set/unset`,
  `unique find`, `unique export` (wikitext and lua), `--completion bash`,
  `tui`, `tui table`, `build verify` and option-argument rejections match Goose
  exit codes and bytes. Embedded data (`data/commands.tsv`, `commands.bin`,
  default builds), the unique snapshot and packaged site assets are resolved
  from the executable path as well as the current directory.
- `goose/tests/fixtures/rejections.tsv`: all 73 rows return the Goose exit code
  and the expected error hint. One row (`unique export ... --snapshot`) differs
  only in the optional `Did you mean '--unique-snapshot'?` suggestion; the
  contract hint for that row is `-`.
- `unique export --all --format lua --output-dir DIR`: all 514 files are
  byte-identical to Goose, including UTF-8 names, Lua control escapes, field
  order and review filenames; `--format wikitext` has the same result.
- `unique export` conflict checks leave existing files untouched and exit 1
  when any target, directory or snapshot path would be overwritten.
- `site export --offline --output-dir DIR`: writes the eight packaged assets
  and `site.json` matching the packaged site kit. This is a deliberate
  difference from the Goose native binary, which reports `site export is
  unavailable in this native build`; Blood implements the local offline form.
- `gem check --baseline FILE -o OUT`: loads and validates the v2 baseline before
  writing, rejects an existing output file and keeps validation errors distinct
  from the missing-game-data error.
- `table catalog --help`, `wiki compare --live`, `wiki audit --live`,
  `build verify` and `build download --offline` match Goose native exit codes
  and text.

## Routes wired

The dispatcher is split by concern: `blood/root/routes.blood` (95 lines,
dispatch), `routes_parse.blood` (458, option/help parsing),
`routes_validate.blood` (211), `routes_unique.blood` (511),
`routes_config.blood` (96), `routes_site.blood` (86),
`routes_tui.blood` (18) and `routes_build.blood` (41).
`blood/cli.blood` now reuses `root.load_command` help metadata instead of
duplicating the command table parse. `blood/root/cli_support.blood` (399
lines) provides shared option, table-loading and publishing helpers used by
the seven `cli_*.blood` drivers.

Every command in `blood/data/commands.tsv` now reaches either a real driver or
an exact native-build error:

- `completion` (`bash`, `zsh`, `fish`, `powershell`) from the embedded command
  table text, byte-identical to Goose.
- `config show/get/set/unset` with INI parsing, validation, normalisation,
  atomic-style writes and `--config FILE`.
- `unique find/export`, `start` (banner/menu, snapshot search, partial guide),
  `tui` and `tui table`, `build verify`, `build download` (offline rejection;
  online returns a limitation), `site export`.
- `table find/export` continue through `blood/cli.blood`; `table catalog` runs
  through the map/module/batch driver.
- `item find/export`, `gem find/check/inspect/export/package`, `mod export`,
  `passive export`, `mastery export`, `area export`, `monster export`,
  `skill export`, `incursion export`, `map export`, `module export`,
  `ascendancy export` and `batch export` run real drivers through
  `root/cli_*.blood` and `gems/*`.
- `schema generate` is a real local schema importer; `wiki *` routes return
  Goose's native-build `unavailable` error.
- `gem find` now uses the real gem catalogue/table loader; `gem package` uses
  temp-and-publish staging and writes drafts, manifest and PNG artwork.

## Differential differences (2 of 41 cases)

These are recorded in full in `docs/blood-differential.md`:

| Cases | Cause |
|---|---|
| `skill export` | Blood accepts the documented `--data-dir`/`--patch`; Goose's parser rejects them (`unrecognized arguments: --data-dir`). |
| `incursion export` | Same Goose parser bug; Blood accepts the options, Goose rejects them. Written reason in `docs/blood-differential.md` Notes. |

All other 39 cases match Goose byte-for-byte (including files). The real
game-data run matches Goose on all 33 cases.

## Known gaps (honest)

- Batch families use in-process transactional staging and atomic promote, not
  OS subprocess isolation. Module and batch fixture output matches Goose.
- `gem package` stays local-index only and does not download uncached bundles.
  Real `gem package` DDS conversion is blocked equally in Blood and Goose by
  the ImageMagick 7 MagickWand requirement; the DDS package path remains a
  Goose/environment fault.
- Item/passive/mastery PNG composition and `--image-format png` resolve DDS
  alias chains and Brotli payloads through `formats.resolve_dds`; PNG encoding
  needs the MagickWand environment when invoking the release binary directly.
  Real PoE 2 item, passive (including indexed 4k artwork), mod and gem outputs
  are covered by the 33-case real gate.
- 4k passive artwork parity is proven on the real indexed build; an unreadable
  index now returns Goose's error. A `Content.ggpk` 4k lookup fallback is not
  exercised by the committed real build and remains untested.
- `start` does not implement the full interactive Goose guide flow.
- Online `build download`, live `wiki *` and upstream `schema generate`
  network paths are unavailable by design in this environment; they return
  Goose-compatible native errors.
