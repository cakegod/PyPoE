# Contributing to PyPoE

Open a pull request against `dev` and describe the behavior you changed and
how you tested it. Use [Conventional Commits](https://www.conventionalcommits.org/).
For a data issue, include the game, build, language and a small reproducer.
Keep credentials and personal configuration out of logs and fixtures.

## Run locally

From the checkout, use [uv](https://docs.astral.sh/uv/getting-started/installation/)
to run the same checks as CI. The Parquet extra enables the optional export
tests and supplies PyArrow for type checking. The TUI extra adds Textual
for the optional interface tests and type checking. Install Lua 5.1 to run the
wiki modules with the same language version as Scribunto.

```sh
uv run --locked --all-extras bash tools/ci/quality.sh
```

Pass a group such as `rules`, `contracts`, `dependencies`, `basedpyright` or
`tests` to rerun just that job. For a local new-cast check set `QUALITY_BASE`
to the target branch SHA. Explain exceptions with `# cast: reason` and name
the rule and reason on lint suppressions. The CI portability and maintenance
reports are advisory; the default type checks are mandatory. GitHub-hosted
security, OS and distribution jobs run separately. Enable repository secret
scanning and push protection in GitHub settings where available.

For local Git hooks, run
`uv run --locked pre-commit install --hook-type pre-commit --hook-type pre-push`.
When changing dependencies, commit the updated `uv.lock` with `pyproject.toml`.
Use `uv build` to build the wheel and source distribution.

## CPython runtime checks

Use CPython 3.15.3 or a newer 3.15 patch. CI follows the 3.15 line;
keep `.python-version` aligned with reviewed Docker patch updates.
Textual inspects callback signatures, so keep postponed annotations on screens
that refer to type-only imports.

On Linux, run `bash tools/ci/runtime.sh` with current uv, Git and a C++ compiler. It uses
separate environments under `.cache/runtime`, not `.venv`. Compare the median
of three equal-work runs, not the setup time. Check the GIL/JIT flags and
checksums. The script installs a pinned pyooz fork into both environments
and tests synthetic Kraken blocks, loose ItemClasses data and gem calculations.
Only the free-threaded trial omits Brotli; do not use it to decode images.
For a real cached build, compare `.cache/runtime/{standard,free}/bin/python`
with `-Werror -m pypoe table export ItemClasses --game 2 --patch BUILD`.
Normal installations keep PyPI pyooz and decode sequentially unless the
extension advertises GIL release. The fork uses at most two workers on large
requests, keeping reads and cache updates on the calling thread.
To profile separately from timing, run
`.cache/runtime/standard/bin/python -m profiling.sampling run -a -m tools.runtime_benchmark`.

## Where code belongs

- [CLI commands](pypoe/cli/commands/) own arguments, progress, exit status and
  output destinations. Both entry points use [frontend.py](pypoe/cli/frontend.py).
- [Game sources](pypoe/game/source/) resolve installations, verify manifests
  and fetch bundles. Keep build-specific layouts in [schemas](pypoe/game/schemas/).
- [Table exports](pypoe/table_export/) share one selection plan and stream
  records to the JSON or Parquet writer.
- [Gem projections](pypoe/wiki/poe2/gems/) serve both audits and releases.
  Only the audit command stages local cache entries. A render is keyed by
  metadata and variant; release matching also uses the granted effect.
- [Publishing](pypoe/wiki/poe2/publishing/) owns MediaWiki access, article
  review and release reconciliation. Keep installable templates, Lua and CSS
  in [site](pypoe/wiki/poe2/site/).

Keep command imports out of readers, builders and writers. The CLI loads
parser modules by name from each game's wiki package, so moving a parser
also requires checking dispatch for both games.

## Exercise a reader

This export uses the [small PoE 1 fixture](tests/fixtures/minimal_data/README.md)
and works without a game install.

```sh
uv run --locked pypoe table export ItemClasses --game 1 --data-dir tests/fixtures/minimal_data -o items.json
```

In a POSIX shell, check the same fixture's layout, unique ID index and rows
with the real-client tests. All three selected checks should pass:

```sh
PYPOE_DATA_DIR="$PWD/tests/fixtures/minimal_data" uv run --locked pytest -q -m "slow or not slow" tests/integration/test_table_specifications.py tests/integration/test_cached_tables.py -k ItemClasses
```

For loose tables, point `PYPOE_DATA_DIR` to the folder **above** `Data/`.
Files under `Data/Balance/` select PoE 2 automatically. For PoE 2 files
only under `Data/`, pass `--poe-version poe2`. Missing tables and checks
that need a client index still skip. An explicit path with neither tables
nor an index is an error when running client checks. Unset the variable
for the normal offline suite.

To test against full tables, set `PYPOE_DATA_DIR` to the game data directory
containing `Bundles2/_.index.bin`. PyPoE reads the PoE 2 build from
`manifest.json` or the folder name. The example uses the default build in a
POSIX shell.

```sh
uv run --locked pypoe build download --patch 1.0.0.5.2
export PYPOE_DATA_DIR="$PWD/.cache/pypoe2/1.0.0.5.2"
uv run --locked pytest -q -m "slow or not slow" tests/integration/test_table_specifications.py tests/integration/test_cached_tables.py
```

Keep offline tests independent of the client cache. Build the native CLI and
release verifier on each revision, then measure on the same host:

```sh
make build
tools/goose build goose/bench/batch_check.goose --offline -o .cache/goose/batch-check
.cache/goose/batch-check bench --patch 1.0.0.5.2 --runs 3
```

Use `batch-check hash` with the same batch options for a single verified
export. Use `batch-check check DIR` to validate an existing batch without
regenerating it. Add `--page-list NEW_FILE` for digest-and-title rows sorted
by title; the ordered aggregate always hashes the unmodified stream.

Each run writes drafts into a fresh temporary directory under `.cache/goose`.
The benchmark measures the native process and its workers, then checks the
ordered page-stream digest outside the timed interval. Pass `--expect-sha256 HASH`
to compare with an earlier revision; `--max-cpu SECONDS` sets an optional
median CPU limit for equivalent **on-disk** runs. The former Python render-only
benchmark is not a comparable timing baseline.

## Update a data source

- **DAT schemas.** Generate a candidate from
  [dat-schema](https://github.com/poe-tool-dev/dat-schema) with
  `uv run --locked pypoe schema generate --upstream --game 1 -o candidate.py`.
  The generator carries forward aliases for the selected game when the
  corresponding fields are still present. Unnamed columns skip numbers that
  would collide with named fields, including interval endpoints. Duplicate
  field or table names for the selected game stop generation before output.
  For PoE 2, use `--game 2` and [regenerate historical differences](docs/plans/redesign.md#shared-table-layouts-and-translation-records). Compare the candidate with
  the installed layouts. Verify row widths, relation targets and unique
  indexes against the client. The input schema marks some repeated keys unique.
  Column aliases live in [virtual_fields.py](pypoe/game/schemas/generator/virtual_fields.py).
- **PoE 2 uniques.** [Refresh and check a candidate](#refresh-poe-2-uniques)
  without changing the bundled snapshot or publishing anything.
- **Wiki changes.** Use the [review guide](docs/guides/release.md) to compare
  proposed edits without publishing. Test publishing code against a fake wiki.

## Refresh PoE 2 uniques

From the checkout, run this once per patch. It creates a candidate beside the
checkout files, not a live edit. A new candidate starts from the
[bundled snapshot](pypoe/resources/poe2/poe2db_uniques.json); reusing a file
requires a valid version 1 snapshot.

```sh
uv run --locked python tools/release/fetch_unique_snapshot.py --refresh --out candidate.json
uv run --locked pypoe unique export --all --unique-snapshot candidate.json --output-dir drafts
```

The first command reads the [PoE2DB index](https://poe2db.tw/us/Unique_item)
and reports additions, changes, missing names and review holds. It fetches
details only for additions or changes to the base, class, requirements or
modifiers. A card must agree with one exact name and base on its detail page.
A failed or ambiguous fetch leaves the candidate untouched. For a large
refresh, add `--cache .cache/poe2db-BUILD` with a **new directory per patch**.
Reuse it to resume the same capture. Cached timestamps remain the original ones.

- Review `unlisted` names instead of deleting them. To confirm a rename, repeat
  the refresh with `--alias "Old Name" "Current Name"`. Both lookup names then
  resolve to one draft. Don't infer a rename from shared art alone.
- If the stash check finds an unlisted name, look up its exact PoE2DB page.
  Add e.g. `--unlisted "Reins of the Lord" Reins_of_the_Lord` to the refresh
  for a manually checked name and `/us/` slug. This requires a complete popup
  including explicit modifiers. It cannot claim another item's URL. Check
  availability separately: an explicit “Drop disabled” is preserved in the draft.
- `review_note` holds a row out of automatic updates, for example when an
  official hotfix disagrees with PoE2DB. Resolve the note before refreshing it.
- To recheck details not visible in index cards (such as drop information),
  replace `--refresh` with `--name Agnar` or repeat `--name` for several items.
  This always fetches fresh pages. Merges retain existing same-name flavour
  and don't import new flavour prose. Review retained drop lines explicitly.
- Review the diff, the source dates and the drafts before replacing the
  bundled file. A full rebuild (omit `--refresh` and `--name`, use a fresh
  `--cache` and a new `--out`) is raw source data, **not** a safe merge:
  it does not preserve holds, historical rows or aliases.

Optionally cross-check current client names. Replace BUILD with the dotted
PoE 2 version. The probe runs offline, reports gaps in both directions and
lists repeated slots separately. A stash entry alone cannot supply item
modifiers or prove a drop. The optional `--check-bases` step also checks
each base/class pair exists, **not** that a particular unique uses that base.
For a names-only check, omit this flag and the last two tables.

```sh
uv run --locked pypoe build download --patch BUILD --table UniqueStashLayout --table Words --table BaseItemTypes --table ItemClasses
uv run --locked python tools/release/probe_unique_data.py --data-dir .cache/pypoe2/BUILD --snapshot candidate.json --check-bases
```

## Credits

[OmegaK2](https://github.com/OmegaK2/PyPoE) created PyPoE.
[brather1ng](https://github.com/brather1ng/RePoE) and the community wiki
maintained subsequent forks. Thanks to Chriskang for VisualGGPK2 and to
chuanhsing of [PoEDB](https://poedb.tw/) for help interpreting schema values
and monster stats. Path of Exile and its game assets belong to
[Grinding Gear Games](https://www.grindinggear.com/).

## Focused mutation testing

Run one module and its tests, not the whole suite. The default example takes
about 20 seconds with a warm environment on a four-core Linux machine:

```sh
uv run --locked --group mutation bash tools/ci/mutate.sh
uv run --locked --group mutation bash tools/ci/mutate.sh pypoe/table_export/plan.py tests/unit/table_export
```

This copies tracked working files (including local edits) into a temporary
directory, runs the selected tests with per-test coverage, then runs Fest with
one worker. Add new tests to Git before running it. Use `--all-extras` if the
tests need the TUI or Parquet. Fest 0.1.3's plugin reported two separator
mutations as surviving even though direct pytest and subprocess runs caught
both, even with two plugin workers. CI parallelizes modules in separate
checkouts. Keep the subprocess backend until that discrepancy is resolved. Check
**no coverage** as well as survivors: untested mutants don't lower the score.

## Goose migration

See the [migration plan](docs/plans/goose.md) for cutover criteria. Run [`tools/goose-analyze`](tools/analysis/README.md) to find complex functions and repeated code before refactoring.
