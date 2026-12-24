# PyPoE

Create a Path of Exile 2 wiki infobox, look up items and gems, or export game
tables for either Path of Exile game. The guided exporter saves a text file on
your computer. **It never publishes a wiki edit.**

## Browse without Python (Linux)

[Build the native app](#build-the-experimental-native-cli-linux-x86-64), then run
`.cache/goose/pypoe web`. Search the included PoE 2 uniques, check any
review note and copy or save the draft. Press Ctrl+C to stop the local server.

Choose **Game data**, then select a game to download, verify or repair a build.
Leave the table field blank for the whole build. For PoE 2, select **Open build**
to browse drafts and **Remember this build** to reopen it next time.

To open a build outside the cache:

```sh
.cache/goose/pypoe web --data-dir /path/to/build
```

Add `--html > drafts.html` to either command to share a standalone catalogue.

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
2 and 3, downloading game data requires the [native app](#build-the-experimental-native-cli-linux-x86-64).
PyPoE asks before downloading.

Prefer repeatable commands? Use `pypoe unique find hail` and
`pypoe unique export Widowhail` to print the same draft offline. See the
[command guide](docs/guides/export.md#command-conventions) for the new
resource-first syntax and how to migrate scripts.

## Browse in the terminal

For the existing Python interface, see the [terminal browser guide](docs/guides/export.md#terminal-browser).

## Review a draft

Compare the values with the game. In the wiki source editor, merge only
the infobox fields you checked. Keep the article text, links and editor notes.
Choose **Show preview** to check the result before saving anything on the wiki.

## Build the experimental native CLI (Linux x86-64)

The Python app calls this executable for game downloads, cache verification and
missing artwork. If installed elsewhere, set `PYPOE_NATIVE` to its full path.

The native build does not require Python or uv. Install the
build prerequisites. On Ubuntu, for example:

```sh
sudo apt install git build-essential curl libicu-dev libbrotli-dev libssl-dev libevent-dev libcurl4-openssl-dev libpcre2-dev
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
  If TinyCC rejects a root-linked test harness with its duplicate `exit`
  symbol error before any test runs, the wrapper retries with native runtime
  checks (`--debug -O0`) and labels the result `checked-native`, not JIT.
- `make reference` installs the optional Python parity environment using uv.
- `make package-native` builds and smoke-tests `.cache/goose/pypoe-linux-x86_64.tar.gz`. Extract it and run `./pypoe-linux-x86_64/pypoe --offline unique find hail` without Python or Goose. The archive is for compatible Linux x86-64 systems: its `runtime-libraries.txt` lists the required shared-library ABIs. It excludes game data and the optional Parquet plugin.
- For optional Parquet export, install the Arrow and Parquet C++ development
  packages with pkg-config metadata before building.
- `make clean` removes built executables and the Parquet plugin, not the compiler,
  Python environment or downloaded game data.

### Running a focused native test

After `make setup` and `make test` have prepared the CLI and parser helper:

```sh
tools/goose-test list goose/tests/description.goose --rows
tools/goose-test run goose/tests/description.goose --debug --case 0
tools/goose-test verify goose/tests/description.goose --jobs 2 --quiet
```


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

- [Native engine coverage and remaining Python-only workflows](docs/plans/goose.md#current-engine-boundary).
- [Offline native wiki maintainer](docs/guides/maintainer-agent.md) for captured-source
  investigation, patch review and [table migration tasks](docs/guides/maintainer-task.md).

- [Export from the command line](docs/guides/export.md) covers installation,
  searching, files, artwork, tables, builds and common problems.
- [Check PoE 2 gems](docs/guides/poe2-skill-rendering.md) explains variants,
  levels and quality.
- [Check and upload artwork](docs/guides/release.md#check-and-upload-artwork) for live pages or local drafts.
- [Review or publish wiki changes](docs/guides/release.md) explains live previews,
  saved plans and recovery.
- [Contribute and test](CONTRIBUTING.md) · [License](LICENSE)
