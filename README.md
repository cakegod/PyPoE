# PyPoE

Create a Path of Exile 2 wiki infobox, look up items and gems, or export game
tables for either Path of Exile game. The guided exporter saves a text file on
your computer. **It never publishes a wiki edit.**

## Make your first draft

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
   It sets up the pinned Python 3.15 runtime and the packages PyPoE needs.
2. On this GitHub page, choose **Code → Download ZIP**. Extract the ZIP to a
   folder you can write to, such as Documents.
3. Open **Start PyPoE.cmd** on Windows or **Start PyPoE.command** on macOS.
   On Linux, open a terminal in the extracted folder and run
   `sh "Start PyPoE.command"`. The first run needs internet access to install the tools.
4. Press **Enter three times** to try the included Widowhail example. Open
   `Widowhail.wiki` in a text editor. It contains the `{{Item}}` text for the infobox.
   The guide prints the full file location and gives later drafts their own names.

Already have PyPoE installed? Run `pypoe start`. You can also run `uv run --locked --no-dev pypoe start`
from the folder containing `pyproject.toml`.

| Choose | What you can make | Where the information comes from |
| --- | --- | --- |
| **1** | Unique item, such as Widowhail | An included [PoE2DB snapshot](https://poe2db.tw/us/Unique_item) that may lag behind the game |
| **2** | Base item, such as Crude Bow | Local PoE 2 game data |
| **3** | Gem, such as Ice Nova | Local PoE 2 game data |

Type part of a name and pick a numbered match. For a renamed unique, try
`The Dancing Mirage` in **1** to get its current draft, `Vow of Naoma`.
In **2**, try `two stone` to choose a ring by its resistances.

Press **Enter** to accept the suggested file, type `-` to print the text,
or type `q` to quit. For choices
2 and 3, PyPoE asks before downloading the game data if you need it
(about 710 MiB for the default build). Keep the folder to reuse the download.

Prefer repeatable commands? Use `pypoe unique find hail` and
`pypoe unique export Widowhail` to print the same draft offline. See the
[command guide](docs/guides/export.md#command-conventions) for the new
resource-first syntax and how to migrate scripts.

## Browse in the terminal

Use a terminal at least **102 columns wide and 30 rows tall**. The selected
row shows its shortcuts; press **F1** for the full list of controls.

To preview without saving a draft, run
`uv run --locked --no-dev --extra tui pypoe tui` in the extracted folder.
Select **Browse → Unique items** and type `Widowhail` to preview the item.
Press **Enter** to see its actions beside the preview. Choose **Save as…**
to create a local draft or **View wikitext** to read it.
**Esc** goes back and **Ctrl+Q** quits. For gems and base items, PyPoE looks
for local game data automatically. Choose **Game data** to switch builds,
add a folder or review a download. Browsing and filtering are local. On Sixel or Kitty graphics terminals,
cached and missing cards load automatically. Loading a card manually still asks
before fetching it. Use `pypoe --offline tui` to disable live operations entirely.

To [save local drafts](docs/guides/export.md#export-a-whole-topic), choose
**Export** on Home and pick a topic. You can also type `draft gems`
on Home. Check the build, language and new folder, then press **Enter**.
The export runs offline.

To check a patch, select a PoE 2 build and choose **Wiki → Compare pages → Areas** (or type
`areas` on Home). Choose a live or offline **Source** on the form. Live comparisons include
[missing artwork](docs/guides/release.md#check-and-upload-artwork) for supported
articles. Comparing saves a local report without editing pages or uploading files. **Wiki → Review history** reopens [comparisons and saved reviews](docs/guides/release.md#review-a-release).
Use **Settings → Wiki account** to sign in. If you remember the login in the OS
keyring, PyPoE signs in automatically on future online launches. Use
`pypoe --offline tui` to skip sign-in and all other network access.
Set article matching, new pages and the
reports folder on each Compare form. Publishing requires a separate confirmation.
Press **F1** for help and **F2** for Settings.

The [optional terminal browser](docs/guides/export.md#terminal-browser)
can also show rows from a local game table. Try it with the small PoE 1
fixture included in the checkout:

```sh
uv run --locked --no-dev --extra tui pypoe tui table --game 1 --data-dir tests/fixtures/minimal_data
```

Search for `ItemClasses`, preview it, then use **←** and **→** to move
between the 105 rows. No game download or wiki login is needed.

## Review a draft

Compare the values with the game. In the wiki source editor, merge only
the infobox fields you checked. Keep the article text, links and editor notes.
Choose **Show preview** to check the result before saving anything on the wiki.

## Build the experimental native CLI (Linux x86-64)

You **do not need Goose** for the Python app above. The native CLI is still
[being ported](docs/plans/goose.md) and does not yet replace the full app.

The native build does not require Python or uv. Install the
build prerequisites. On Ubuntu, for example:

```sh
sudo apt install git build-essential curl libicu-dev libbrotli-dev libssl-dev
```

From a fresh checkout:

```sh
git clone --branch refactor/goose https://github.com/cakegod/PyPoE.git
cd PyPoE
make setup
make build
.cache/goose/pypoe --offline unique find hail
```

The example prints `Spinehail` and `Widowhail` without downloading game data.
Setup and the first build need internet access. Setup verifies and installs
Goose v2026.6 in `.cache/goose/` and builds the included `goose-lint`.
A normal clone includes the linter sources. No sibling repositories, submodule
commands or shell configuration are required. To use an existing v2026.6 compiler, set `GOOSE_BIN` to its absolute
path for setup and subsequent commands, e.g. `make GOOSE_BIN=/opt/goose/goose setup`.

- `make run ARGS="--offline unique find hail"` builds and runs the CLI.
- `make check` checks formatting and types for the CLI, benchmarks and tests.
  Framework suites use `tools/goose-test check`, which validates the debug
  frontend and the native compile/link, so missing C headers or symbols fail
  with exit 3 instead of passing. `make format` rewrites Goose files.
- `make lint` checks application and test sources with warnings treated as errors.
- `make test-lint` runs the [vendored linter](tools/vendor/goose-lint/README.md)'s
  compiler-backed regression suite with the same compiler.
- `make test-framework` runs the [goose-test](tools/vendor/goose-test/README.md) regression suite, including the migration feedback checks in `tools/vendor/goose-test/tests/feedback.sh`.
- `make verify` runs linting, both tool suites and `make test`.
- `make test` checks, builds and runs native tests in debug and compiled modes.
- `make reference` installs the optional Python parity environment using uv.
- For optional Parquet export, install the Arrow and Parquet C++ development
  packages with pkg-config metadata before building.
- `make clean` removes built executables and the Parquet plugin, not the compiler,
  Python environment or downloaded game data.

### Running a focused native test

After `make setup`, `make test` prepares the CLI and parser used by integration
tests. For suites that import `testing`, use the checked-in wrapper directly:

```sh
tools/goose-test list goose/tests/description.goose
tools/goose-test list goose/tests/description.goose --rows
tools/goose-test check goose/tests/description.goose
tools/goose-test run goose/tests/description.goose --debug --case 0
tools/goose-test verify goose/tests/description.goose --jobs 2 --quiet
tools/goose-test verify-many goose/tests/description.goose goose/tests/table_paths.goose --jobs 2 --quiet
tools/goose-test run goose/tests/local_client.goose --filter lookup --json .cache/goose/lookup.jsonl
```

`verify` runs the same selection first in debug mode, then compiled with
contained workers, labels both runs `[debug]`/`[native]`, and keeps both
backends in JSONL/JUnit reports. `verify-many` preserves per-suite boundaries
and prints one aggregate line. `list` lists `test_*` functions; `list --rows`
lists emitted row outcomes with canonical row IDs. `GOOSE_TEST_JOBS` controls
the compiled worker count in `make test` (default 2). `tools/goose-test` sets
`GOOSE_WRAPPER`, `PYPOE_TEST_REPO` and `PYPOE_TEST_PARQUET` and changes to the
repository root. Counts separate `functions`, `iterations`, `assertions` and
emitted outcomes (`passed`/`failed`/`skipped`/`pending`), not the original
pytest cases tracked in the migration inventory. See the
[project test plan](docs/plans/goose-test.md) for prerequisites, commands,
environment gates, the embed rule, migration counts and cloud limits; see the
[framework plan](tools/vendor/goose-test/docs/plan.md) for design, verification notes and measured boundaries.

Game-data checks are opt-in and skip with a reason naming the game and variable
when unset. `PYPOE_TEST_CLIENT` selects a PoE 1 client for the workflow and
modifier checks; `tools/ci/goose-tests.sh` also accepts `PYPOE_DATA_DIR` as a
PoE 1-only alias. `PYPOE_TEST_POE2_CLIENT` accepts one or more
newline-separated PoE 2 client roots for the skills and uncut-source checks.
`PYPOE_ARGUMENT_TOPICS` accepts newline-separated topic names for indexed
selection checks. External client validation uses `PYPOE_CLIENT_ROOT`,
`PYPOE_CLIENT_GAME`, `PYPOE_CLIENT_PATCH` and optional `PYPOE_CLIENT_CORE=1`;
other opt-in modes use `PYPOE_GEM_FORMAT_PATHS` and
`PYPOE_TRANSLATION_PATHS` (newline-separated paths) and
`PYPOE_DECIMAL_FORMAT=1` (legacy decimal mode, reported as pending, never
passed). A skipped-only or pending-only selection exits 4 unless
`--allow-skipped` is given; `--fail-on-skipped` rejects them. `make test` builds
the parser helper with `tools/goose build goose/tests/support/arguments_cli.goose
--offline -o .cache/goose/arguments`.

### Updating vendored tools (maintainers only)

`tools/vendor/goose-lint` is a squashed Git subtree, not a submodule. To update
it from an independent repository, set `LINT_REPO` to its Git URL or local path,
then run from the project root with a clean working tree:

```sh
git subtree pull --prefix=tools/vendor/goose-lint "$LINT_REPO" main --squash
make lint test-lint
# Likewise for the independent test framework:
git subtree pull --prefix=tools/vendor/goose-test "$TEST_REPO" main --squash
make test-framework
```

To export changes made here for upstream review, use
`git subtree split --prefix=tools/vendor/goose-lint -b lint-review` and push
that branch to the linter repository. Neither operation is needed for normal builds.

## Go further

- [Export from the command line](docs/guides/export.md) covers installation,
  searching, files, artwork, tables, builds and common problems.
- [Check PoE 2 gems](docs/guides/poe2-skill-rendering.md) explains variants,
  levels and quality.
- [Check and upload artwork](docs/guides/release.md#check-and-upload-artwork) for live pages or local drafts.
- [Review or publish wiki changes](docs/guides/release.md) explains live previews,
  saved plans and recovery.
- **Current priority:** [Wiki update plan](docs/plans/wiki-updates.md) — review
  patch changes and export wiki drafts.
- **Long-term goal:** [Complete client export master plan](docs/plans/complete-client-export.md)
  — preserve and verify client data for both games.
- [Contribute and test](CONTRIBUTING.md) · [License](LICENSE)
