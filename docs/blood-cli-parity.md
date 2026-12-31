# Blood CLI route parity evidence

Compared the Blood CLI (`blood/pypoe_blood`), the real Goose CLI
(`.cache/goose/pypoe`) and the Python oracle on the checked-in fixtures and on
temporary working directories, away from the repository root.

## Verified matches

- `blood check`: `ok: check`; `blood test`: 477 passed, 0 failed, 0 refused.
- `blood build --release`: `ok: built pypoe_blood.main -> pypoe_blood`.
- `tools/blood/parity.py`: `RESULT PASS` (9 table export option sets, 4 table
  find cases, `--help`; the `/missing` case compares Blood against Goose
  directly and records the Python error-wording difference).
- `tools/blood/compare-goose.py --write docs/blood-goose-parity.md`:
  PASS on all export and find cases.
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

## Routes wired

The dispatcher in `blood/root/routes.blood` parses argv with the command index
(options, aliases, short clusters, `--`, duplicate detection, blank checks,
subcommand hints), prints command help, and handles:

- `completion` (`bash`, `zsh`, `fish`, `powershell`) from the embedded command
  table text, byte-identical to Goose.
- `config show/get/set/unset` with INI parsing, validation, normalisation,
  atomic-style writes and `--config FILE`.
- `unique find/export`, `start` (guide banner and snapshot search), `tui` and
  `tui table` (native non-interactive errors), `build verify`, `build download`
  (offline rejection; online returns a typed limitation), `site export`.
- `table find/export` continue through `blood/cli.blood`; invalid table
  subcommands now produce the Goose `invalid choice` hint, and `table --help`
  prints the table command help.
- All remaining routes parse and validate their documented options and then
  return a route-specific typed error. They never print placeholder output.

## Known gaps (honest)

- Bulk exporters (`item`, `mod`, `passive`, `area`, `ascendancy`, `skill`,
  `monster`, `mastery`, `incursion`, `map`, `module`, `batch`) and the gem
  export/check/inspect/package/find paths validate options and report the
  Goose-style missing-data error, but with a supplied `--data-dir` they still
  return a typed "not available for local data in the Blood build yet" error.
  Their helper-level Blood ports exist, but the table-to-draft CLI adapters
  are not complete.
- `table catalog`, `wiki compare/review/publish/verify/login/audit`,
  `schema generate`, and online `build download` return typed limitations.
- `start` does not implement the full interactive guide flow (prompts, draft
  writes, back/cancel, download prompts).
- `gem check` baseline validation uses the default English language rather
  than loading the configured language before validation.
