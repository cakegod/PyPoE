# PyPoE → Goose migration

Branch `refactor/goose` starts at `38c7f01b` (`fix/survey`). Target:
[aardappel Goose](https://aardappel.github.io/goose/), not Go or the Goose AI agent.
The goal is a standalone Goose application. Python remains the shipped application
and executable reference until replacement behavior is demonstrated. The native CLI searches local catalogues and exports tables and unique
drafts without running Python. The build uses the locked Python environment for
schema and rule generation. Python also supplies the reference tests.

## Local setup (Linux x86-64)

Run from the HDD checkout root. Requires Bash, curl, GNU coreutils, tar, gzip and
C and C++ compilers, glibc with `renameat2`, and ICU and Brotli development
headers and libraries (`pkg-config --modversion icu-uc libbrotlidec`). Provision
`.venv` as described below before the first build. The wrapper
does not install system dependencies or change PATH.

```sh
tools/goose install  # once per fresh checkout; skip if already installed
tools/goose version
tools/goose toolchain
bash tools/ci/goose.sh
```

The wrapper verifies the [v2026.6 release](https://github.com/aardappel/goose/releases/tag/v2026.6)
archive against a pinned SHA-256 before extraction. It keeps the compiler, local
manuals, packages, C intermediates and temporary files under `.cache/goose/`.
Use that directory for executable outputs too. It is disposable when idle.
For upgrades review the release notes, update version and digest together, and
re-run from a clean cache. Use the bundled `docs/` for version-specific examples;
the [online reference](https://aardappel.github.io/goose/docs/reference.html) may differ.

CI checks formatting and runs each `goose/tests/*.goose` program through type
checking, debug execution and a native build. The table test consumes a fresh
export produced by the native CLI and checks known fixture values without
consulting Python. CI separately runs the Python comparison suites. Python quality jobs remain required.

Use the existing `.venv` for the build and Python checks. If provisioning a new one, keep uv's
managed Python, downloads and temporary files on the HDD too (Bash):

```bash
export UV_CACHE_DIR="$PWD/.cache/uv" UV_PYTHON_INSTALL_DIR="$PWD/.cache/python"
export TMPDIR="$PWD/.cache/tmp" XDG_CACHE_HOME="$PWD/.cache/xdg"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
uv sync --locked --all-extras
```

## Phase 1: offline unique CLI (Linux x86-64)

```sh
bash tools/ci/goose.sh
.cache/goose/pypoe --offline unique find hail
.cache/goose/pypoe --offline unique export Widowhail
.cache/goose/pypoe --offline start unique hail
```

`goose/main.goose` embeds the tracked PoE2DB JSON at build time, so the binary
also works outside the checkout. Rebuild after refreshing the snapshot. Use
`--unique-snapshot FILE` on `unique find` or `unique export` to read another
local file. These commands do not depend on game settings; `--config` does
not load or write a config file. The guide saves unique drafts natively. See below for item and gem selection.

`goose/unicode.c` calls system ICU (Unicode License) for case folding and
canonical decomposition. It writes into caller-owned storage and fails on
conversion errors. `goose/files.c` uses Linux `mkdtemp` and `renameat2` with
`RENAME_NOREPLACE` to publish a complete file or folder from the same parent.
A conflicting destination or unsupported filesystem fails without replacing
the destination. Other operating systems need equivalent no-replace semantics.

### Regression checks

```sh
bash tools/ci/goose-parity.sh .cache/goose/pypoe
.venv/bin/python -m pytest -q tests/integration/test_unique_commands.py tests/unit/support/test_names.py tests/unit/wiki/poe2/test_poe2_uniques.py tests/unit/test_cli_contract.py tests/unit/test_guide.py tests/unit/test_atomic_output.py
```

The first command compares status, stdout and stderr including all bundled
wikitext drafts, Unicode queries, aliases, malformed input, help, guide retries
and cancellation. It also compares files and split directories, checks existing
files and symlinks, and tests a numbered default save outside the checkout.
The second runs the Python reference tests, not the native candidate. Keep
`pypoe/support/names.py`, `pypoe/wiki/poe2/uniques.py` and `pypoe/cli/guide.py`
as the behavior references. These checks do not certify every CLI option,
Unicode edge case, filesystem failure or platform.

## Phase 2: local game data (Linux x86-64)

```sh
bash tools/ci/goose.sh
.cache/goose/pypoe --offline item find bow --data-dir /path/to/poe2
.cache/goose/pypoe --offline gem find ice --data-dir /path/to/poe2 --language English
.cache/goose/pypoe --offline start item 'Crude Bow' --data-dir /path/to/poe2
```

Use a client directory, extracted `Data/Balance` parent, or downloaded build root.
`--patch` overrides layout inference. Without `--data-dir`, `--patch BUILD` uses
`.cache/pypoe2/BUILD`. Otherwise the reader checks `PYPOE2_DATA_DIR`, the
`[Config]` section of `--config FILE` or `~/.PyPoE/exporter.conf` (`poe2_data_dir`,
`build2`, `language`), then Linux Steam libraries. No downloads, config writes or
sparse cache merges. An unversioned install is matched against both ItemClasses
and BaseItemTypes delimiters, newest first; specify the patch for ambiguous
layouts. `start item` and `start gem` select a real name and print a quoted
Python export command. They **do not** execute it or write a partial draft.

### Implementation and dependencies

- `tools/ci/goose-schema.sh` converts the tracked Python schemas and name rules
  into ignored TSV files embedded by Goose. Regenerate after schema changes.
  `goose/game/` reads DAT32/64 scalars, references, lists, UTF-16, inline
  languages and common numeric CSD variants. It also exposes gem requirements.
- `goose/storage/` reads loose tables and indexed bundles (including `Content.ggpk`).
  It uses bounded reads for the index and requested spans (256 MiB each), with
  up to 4 MiB decoded per chunk. Use trusted client files. A native decoder is not
  an isolation boundary. The index is held in memory, not streamed from disk.
- `tools/ci/goose-codec.sh` fetches the SHA-256-pinned pyooz 0.0.8 source from
  PyPI on the first build and caches it on the checkout disk. Only its GPL-3.0+
  C++ decoder is compiled, not the Python extension. The adapter passes
  caller-owned buffers with the required 64 bytes of output padding. Brotli uses
  the system `libbrotlidec` (MIT); no third-party binaries are committed.

### Verification and limits

```sh
bash tools/ci/goose-discovery.sh     # synthetic bilingual data, GGPK v2/v4, config and Steam
bash tools/ci/goose-game.sh /path/to/poe1 /path/to/poe2  # optional, both caches required
.venv/bin/python -m pytest -q tests/unit/game
```

Real caches tested: PoE 1 `3.30.0.9.2` and PoE 2 `1.0.0.5.2`. The optional
comparison checks the bytes of ItemClasses and BaseItemTypes in each game
and the full PoE 2 item and gem name lists. It is not proof of all-table parity.
PoE 1 data is exposed through the reader, not the PoE 2 name-search commands.
Keep Python for full wiki rendering, CSD include resolution and
data-dependent quantifiers, other specialist formats, sparse clients, non-Linux
installation detection, and the remaining game-data functionality. Unsupported
numeric modifiers return no translation rather than an invented result.

## Phase 3: table search and export

```sh
.cache/goose/pypoe --offline table find ItemClass --game 1
.cache/goose/pypoe --offline table export --game 1 --data-dir tests/fixtures/minimal_data \
    ItemClasses --objects --compact -o items.json
.cache/goose/pypoe --offline table export --game 2 --data-dir /path/to/poe2 \
    ItemClasses BaseItemTypes --format parquet --output-dir tables
```

Search uses the embedded catalogue, not installed game files. Exports read local
DAT tables. Give the build with `--patch` for unversioned PoE 2 sources. Use
`--language French` for localized lookup or give an exact client path. `--all`
skips absent schema tables but fails if an indexed bundle cannot be read.
`--help` lists JSON-only options including virtual headers and record lengths.

- JSON is emitted one row at a time into staging. Even stdout needs enough
  working disk space for the complete JSON document; run from the HDD checkout.
  A decode failure must not print a partial document. File and directory
  destinations must be new and are published via a no-replace rename.
- JSON and search do not require Arrow. To enable Parquet, use the HDD setup
  above with `uv sync --locked --extra parquet`, then `bash tools/ci/goose.sh`.
  `tools/ci/goose-parquet.sh` compiles the optional C++20 adapter beside the
  executable using the wheel's Arrow and Parquet shared libraries. No Python
  interpreter is loaded. Rebuild after moving the environment or updating Arrow;
  the local adapter references the build environment's library location.
- Parquet writes one Zstandard-compressed file per table, with a non-nullable
  `_rowid` and physical columns in 16,384-row batches. The reader still holds
  one decoded DAT source at a time, subject to the Phase 2 size limits.
- `bash tools/ci/goose-tables.sh` compares schema searches and JSON bytes to
  Python, reads back Parquet schemas and values when available, and tests late
  failures and output protection. Marked cases in `tests/integration/test_dat_export.py`
  also run against Goose with `--with-goose`. Additional manual comparisons
  covered ItemClasses and BaseItemTypes in both Phase 2 real caches, not every
  table or every error message.

## Phase 3.5: test migration

Run from the checkout root with the locked environment and Parquet extra.

```sh
export TMPDIR="$PWD/.cache/goose/tmp"
mkdir -p "$TMPDIR"
bash tools/ci/goose.sh                 # build, then native debug + compiled tests
bash tools/ci/goose-tests.sh           # rerun native tests using the existing CLI
.venv/bin/python -m pytest -q --with-goose -m shared_cli tests
bash tools/ci/goose-inventory.sh       # all cases, including slow, without executing them
```

[Inventory by module](goose-tests.md) counts each original pytest case once,
not twice for two backends. Collection uses `--poe-version generated` without
`PYPOE_DATA_DIR` so local installations do not change the baseline. The detailed
report `.cache/goose/inventory.tsv` lists status, evidence and pytest node ID.
These are migration assignments, **not** pass counts or line coverage. Python-only
pytest remains the default. Differential scripts remain useful, but a matching
Python result alone does not count as a port.

- **Shared**: `@pytest.mark.shared_cli` on offline contracts using `exporter_cli`.
  With `--with-goose`, pytest repeats the same assertions with the in-process
  Python runner and the compiled CLI subprocess. Both use the test's isolated
  working directory and environment. Do not mark tests requiring Python
  monkeypatches inside the application or interactive stdin.
- **Ported**: `@pytest.mark.ported("language.goose")` names a program in
  `goose/tests/` covering the same assertions, including every parameter. Add a
  new `.goose` file there with `fn main()`; abort with a specific message on
  failure. The runner checks and runs each in debug and compiled mode. For
  CLI output tests, pipe the binary's stdout through `run_test` like `tables.goose`.
  Share fixtures in `tests/fixtures/`, e.g. `gem_requirements.tsv`. Keep the
  original Python assertions until retirement.
- **Obsolete**: `@pytest.mark.obsolete("specific reason")` only for behavior
  genuinely irrelevant to the replacement, not an unimplemented feature.
- **Pending**: the default. Partial coverage is pending. Native-only tests do
  not increase migration counts unless tied to equivalent Python cases.

For each port, identify the cases, run failing tests first, implement the
behavior, run both backends and the relevant parity scripts, then review the
inventory diff. After intentional changes copy `.cache/goose/inventory.md` to
`docs/plans/goose-tests.md` and rerun the inventory check. CI rejects conflicting
markers, missing native references and stale module counts. Changes to the
assertions themselves still require review.

## Migration checklist

Each row is a milestone, not a single commit. Split by command or format and
record the passing tests alongside each completed item. Investigate dependency
blockers early; do not assume Python packages have Goose equivalents.

- [x] Pin compiler, exercise native JSON parsing, add CI and CLI comparison tooling.
- [x] **Offline unique CLI** — `unique find`, `unique export` and the unique
  path through `start`. Linux validation: 68 CLI comparisons, file/directory
  checks and 231 Python reference tests (commands above).
- [x] **Local game-data core** — binary readers, local source discovery, native
  codecs, linked item/gem catalogues, guide selection, common numeric stat
  rules and gem calculations. See Phase 2 for the exact coverage.
- [ ] **Game-data parity** — remaining formats, data-dependent translations,
  sparse source handling, other platforms and full native item/gem rendering.
- [x] **Tables** — local schema search, JSON and optional Parquet. See Phase 3
  for the verified scope and runtime library requirements.
- [x] **Test migration infrastructure** — shared CLI contracts, native runner and inventory.
- [ ] **Port outstanding tests** — track pending cases by module through cutover.
- [ ] **Drafts and wiki models** — `pypoe/export`, `pypoe/wiki`, `pypoe/resources`.
  Port one topic and game at a time; compare local batch files, markup, localized
  values, image handling and cancellation. Check parser and Pillow alternatives.
- [ ] **Connected workflows** — downloads, cache integrity, review history,
  MediaWiki API and release actions. Prove TLS verification, OS keyring storage,
  safe XML parsing, retries and explicit write confirmation with fakes. Offline
  mode must not contact services or attempt login. Keep live tests opt-in.
- [ ] **Terminal UI** — replace Textual/Rich, image protocols and browser-backed
  previews. Verify keyboard navigation, accessibility, resizing, cancellation
  and offline operation against `tests/unit/tui` and integration tests.
- [ ] **Distribution and tooling** — inventory `PyPoE.py`, `pypoe/__main__.py`,
  `compat.py`, public imports, launchers, completions, Docker, `tools/`, CI,
  fixtures and documentation. Decide Python API compatibility before removing
  packaging. Port remaining utilities and regression coverage; account for every
  dependency and optional extra in `pyproject.toml` before retiring `uv.lock`.

For missing libraries, first build a small proof on real fixtures. Record the
chosen library, license, supported targets, ownership and failure handling before
adding a C binding. If blocked, leave the Python path intact and mark the gap.
Never substitute a reduced feature set without approval.

## Cutover and rollback

Require parity on Linux, macOS and Windows, including resource lookup from outside
the checkout, paths with spaces, fresh installs and upgrades. Compare latency and
peak memory on matching data with the existing `tools/runtime_benchmark.py` and
`tools/browser_benchmark.py` workloads. Verify offline runs, config compatibility,
no lost drafts and no leaked credentials. Keep a last-known-good Python release
and test restoration before changing launchers in a separate reversible commit.
Retire Python only after equivalent tests run independently of the reference.
