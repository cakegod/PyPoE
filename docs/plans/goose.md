# PyPoE → Goose migration

Branch `refactor/goose` starts at `38c7f01b` (`fix/survey`). Target:
[aardappel Goose](https://aardappel.github.io/goose/), not Go or the Goose AI agent.
The goal is a standalone Goose application. Python remains the shipped application
and executable reference until replacement behavior is demonstrated. No command
has been ported yet. Do not mix the two runtimes silently.

## Local setup (Linux x86-64)

Run from the HDD checkout root. Requires Bash, curl, GNU coreutils, tar, gzip and
an existing C compiler. No sudo, PATH changes or global package installation.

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
checking, debug execution and a native build. The initial test reads the bundled
PoE2DB JSON and verifies nonempty names and the declared record count. It does
not implement search. Python quality jobs remain required.

Use the existing `.venv` for Python checks. If provisioning a new one, keep uv's
managed Python, downloads and temporary files on the HDD too (Bash):

```bash
export UV_CACHE_DIR="$PWD/.cache/uv" UV_PYTHON_INSTALL_DIR="$PWD/.cache/python"
export TMPDIR="$PWD/.cache/tmp" XDG_CACHE_HOME="$PWD/.cache/xdg"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
uv sync --locked --all-extras
```

## First implementation ticket: offline unique search

Start with `pypoe/wiki/contract.py`, `pypoe/wiki/poe2/uniques.py`,
`pypoe/support/names.py` and `tests/integration/test_unique_commands.py`.
Create `goose/main.goose` when implementing the first command. Read the existing
snapshot, not a copied database. Support `--offline unique find [TEXT]` and
`--unique-snapshot FILE`. Preserve alias resolution, canonical ordering, Unicode
case folding and normalization, and invalid-source errors. Prove a Unicode
solution before claiming parity; ASCII lowercasing is insufficient.

```sh
.venv/bin/python -m pytest -q tests/integration/test_unique_commands.py tests/unit/support/test_names.py tests/unit/wiki/poe2/test_poe2_uniques.py
# Harness self-check now (not proof of a port):
bash tools/ci/goose-parity.sh .venv/bin/pypoe
# Once goose/main.goose exists:
tools/goose build goose/main.goose -o .cache/goose/pypoe
bash tools/ci/goose-parity.sh .cache/goose/pypoe
```

The harness compares status and both output streams for `hail`, an alias, full
listing, no matches and a missing file. Add omitted query, accented names,
duplicate/malformed snapshots and custom paths. Wire candidate parity into CI
with the Python reference when the first route works. No downloads or game
installation are needed for these cases.

## Migration checklist

Each row is a milestone, not a single commit. Split by command or format and
record the passing tests alongside each completed item. Investigate dependency
blockers early; do not assume Python packages have Goose equivalents.

- [x] Pin compiler, exercise native JSON parsing, add CI and CLI comparison tooling.
- [ ] **Offline CLI and support** — first ticket above, then unique export and
  `start`. Match Widowhail draft bytes, prompts, exit codes, config, diagnostics,
  atomic saves and no-overwrite behavior. Check `tests/unit/test_cli_contract.py`,
  `test_guide.py` and `test_atomic_output.py` in the same directory.
- [ ] **Game data** — `pypoe/game` constants, schemas, formats, storage, sources,
  installation and simulation. Start with `tests/fixtures/minimal_data/Data/ItemClasses.datc64`,
  `tests/unit/game/formats/test_dat*.py` and synthetic layouts in `tests/integration/conftest.py`.
  Verify both games, UTF-16, bad offsets, truncation, translations and bounded
  memory. Evaluate Brotli and pyooz replacements before bundle support.
- [ ] **Tables** — `pypoe/table_export`, schema and resource loading. Compare
  `tests/integration/test_dat_export.py` results, column ordering, nulls and
  binary values. Resolve optional PyArrow/Parquet support explicitly.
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
