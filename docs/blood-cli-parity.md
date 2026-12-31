# Blood CLI route parity evidence

Compared the Blood CLI (`blood/pypoe_blood`), the real Goose CLI
(`.cache/goose/pypoe`) and the Python oracle on the checked-in fixtures and on
temporary working directories, away from the repository root.

## Verified matches

- `blood check`: `ok: check`; `blood test`: **629 passed**, 0 failed, 0
  refused; `blood lint`: exit 0 with **0 warnings**; release build succeeds.
- `tools/blood/parity.py`: `RESULT PASS` (9 table export option sets, 4 table
  find cases, `--help`; the `/missing` case compares Blood against Goose
  directly and records the Python error-wording difference).
- `tools/blood/compare-goose.py --write docs/blood-goose-parity.md`:
  PASS on all export and find cases.
- `tools/blood/differential.py --write docs/blood-differential.md`: **41
  cases, Blood = Goose on 29, Blood != Goose on 12** (details below and in
  `docs/blood-differential.md`).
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
  and `site.json` matching Python's packaged kit. This is a deliberate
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

## Differential differences (12 of 41 cases)

These are recorded in full in `docs/blood-differential.md`:

| Cases | Cause |
|---|---|
| `gem check`, `gem export`, `gem inspect`, `gem package` | Both now read the shared synthetic `Bundles2` index and agree on rc for check/export, but Blood still omits empty `tags`/`gem_tags`, equipment restrictions, static/level progression rows and the missing-description review finding; package reports a different missing `ItemVisualIdentity` error. |
| `table catalog` | The synthetic bundle index works for gem commands, but Goose/Python still reject it for catalog's directory-scan path; fixture/index limitation. |
| `mod export` | Goose detects the conflicting-range fixture and emits `mod_ModFire - review.txt` with a Review line; Blood emits plain `mod_ModFire.txt` and no hold note. Real gap. |
| `passive export` | Goose requires `PassiveSkillTrees.dat64`, which the synthetic fixture does not provide; Blood tolerates the missing optional table. Fixture/optional-table difference. |
| `area export`, `monster export` | Synthetic DAT text/reference layout is rejected by Goose (`Invalid FlavourText text`, `Invalid MonsterVarieties.MonsterCategory`); Blood accepts its own loose fixture. |
| `skill export`, `incursion export` | Goose's native parser rejects `--data-dir` for these synthetic cases (`unrecognized arguments: --data-dir`), while Blood accepts it; Python reports a flag conflict. |
| `batch export` | The synthetic fixture causes Goose families to fail and emits different page/stream/report files; Blood's in-process batch writes a different set of pages. Real/fixture divergence. |

Five further listed cases (`wiki compare`, `wiki audit`, `item export`,
`ascendancy export`, `module export`) are **Blood = Goose with only Python
differing**; they are not Blood-vs-Goose mismatches.

## Known gaps (honest)

- `gem` projection still lacks every Goose minion/command action-section and
  meta-support case; `gem package` does not download uncached bundles.
- Bulk exporters: item outcome/soulcore/charm text is now CSD-backed but omits
  some Goose edge cases; PNG artwork composition/resizing is missing (DDS and
  MD5SUM work); passive/mastery PNG output is missing; skill PoE 2 schema
  variants and full quality translation are incomplete; batch families are
  isolated transactionally in-process rather than through worker processes;
  some map/module artwork topics are missing.
- `start` does not implement the full interactive Goose guide flow.
- Online `build download`, live `wiki *` and upstream `schema generate`
  network paths are unavailable by design in this environment; they return
  Goose-compatible native errors.
- `table catalog` and gem commands intentionally work on loose extracted data
  as well as bundle indexes, so they can succeed where Goose native fails on
  a loose-only fixture.
