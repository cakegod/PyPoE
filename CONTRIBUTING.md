# Contributing to PyPoE

Open a pull request against `dev` and describe the behavior you changed and
how you tested it. Use [Conventional Commits](https://www.conventionalcommits.org/).
For a data issue, include the game, build, language and a small reproducer.
Keep credentials and personal configuration out of logs and fixtures.

## Run locally

From the checkout, use [uv](https://docs.astral.sh/uv/getting-started/installation/)
to run the same checks as CI. The Parquet extra enables the optional export
tests and supplies PyArrow for type checking. Install Lua 5.1 to run the
wiki modules with the same language version as Scribunto.

```sh
uv run --locked --extra parquet pytest -q
uv run --locked --extra parquet ty check
uv run --locked ruff check
uv run --locked ruff format --check
```

For local Git hooks, run
`uv run --locked pre-commit install --hook-type pre-commit --hook-type pre-push`.
When changing dependencies, commit the updated `uv.lock` with `pyproject.toml`.
Use `uv build` to build the wheel and source distribution.

## Where code belongs

- [CLI commands](PyPoE/cli/commands/) own arguments, progress, exit status and
  output destinations. Both entry points use [frontend.py](PyPoE/cli/frontend.py).
- [Game sources](PyPoE/game/source/) resolve installations, verify manifests
  and fetch bundles. Keep build-specific layouts in [schemas](PyPoE/game/schemas/).
- [Table exports](PyPoE/table_export/) share one selection plan and stream
  records to the JSON or Parquet writer.
- [Gem projections](PyPoE/wiki/poe2/gems/) serve both audits and releases.
  Only the audit command stages local cache entries. A render is keyed by
  metadata and variant; release matching also uses the granted effect.
- [Publishing](PyPoE/wiki/poe2/publishing/) owns MediaWiki access, article
  review and release reconciliation. Keep installable templates, Lua and CSS
  in [site](PyPoE/wiki/poe2/site/).

Keep command imports out of readers, builders and writers. The CLI loads
parser modules by name from each game's wiki package, so moving a parser
also requires checking dispatch for both games.

## Exercise a reader

This export uses the [small PoE 1 fixture](tests/fixtures/minimal_data/README.md)
and works without a game install.

```sh
uv run --locked pypoe export table ItemClasses --game 1 --data-dir tests/fixtures/minimal_data -o items.json
```

To test against full tables, set `PYPOE_DATA_DIR` to the game data directory
containing `Bundles2/_.index.bin`. PyPoE reads the PoE 2 build from
`manifest.json` or the folder name. The following example uses the default
download in a POSIX shell.

```sh
uv run --locked pypoe data download 1.0.0.2.8
export PYPOE_DATA_DIR="$PWD/.cache/pypoe2/1.0.0.2.8"
uv run --locked pytest -q -m "slow or not slow" tests/integration/test_table_specifications.py tests/integration/test_cached_tables.py
```

Keep the offline tests independent of the cache. To compare export performance,
run `uv run --locked python tools/release/bench_wiki.py --patch 1.0.0.2.8 --runs 3`
on each revision on the same host. The benchmark checks the rendered titles
and text across runs, without writing the pages to disk. Pass
`--expect-sha256 HASH` with the first revision's digest to check the second.
Compare median times and peak memory. A failed or empty export, a digest
change or a median CPU time above the printed limit fails the check.

## Update a data source

- **DAT schemas.** Generate a candidate from
  [dat-schema](https://github.com/poe-tool-dev/dat-schema) with
  `uv run --locked pypoe data schema --game 1 -o candidate.py`.
  The generator carries forward aliases for the selected game when the
  corresponding fields are still present.
  For PoE 2, use `--game 2` and keep version-specific changes in the
  [1.0 layouts](PyPoE/game/schemas/poe2_1_0.py). Compare the candidate with
  the installed layouts. Verify row widths, relation targets and unique
  indexes against the client. The input schema marks some repeated keys unique.
  Column aliases live in [virtual_fields.py](PyPoE/game/schemas/generator/virtual_fields.py).
- **PoE 2 uniques.** The offline snapshot comes from PoE2DB, not a game
  build. To add or refresh an exact name without crawling every page, run
  `uv run --locked python tools/release/fetch_unique_snapshot.py --name Agnar --out candidate.json`.
  Repeat `--name` for several items. A new candidate starts from the bundled
  snapshot; an existing one must be a valid version 1 snapshot. The tool
  bypasses the HTML cache and fetches only the list and selected pages.
  It keeps existing flavour text and adds no new flavour text. Check the
  row's `source_url` and `fetched_at`; list metadata stays at the original date.
  Missing or ambiguous names fail without replacing the file.
  Review the diff and run `pypoe export unique Agnar --snapshot candidate.json`
  before replacing the [snapshot](PyPoE/resources/poe2/poe2db_uniques.json).
  For a full refresh, use a fresh HTML cache and a separate output:
  `uv run --locked python tools/release/fetch_unique_snapshot.py --cache .cache/poe2db-new --out full.json`.
- **Wiki changes.** Use the [review guide](docs/guides/release.md) to compare
  proposed edits without publishing. Test publishing code against a fake wiki.

## Credits

[OmegaK2](https://github.com/OmegaK2/PyPoE) created PyPoE.
[brather1ng](https://github.com/brather1ng/RePoE) and the community wiki
maintained subsequent forks. Thanks to Chriskang for VisualGGPK2 and to
chuanhsing of [PoEDB](https://poedb.tw/) for help interpreting schema values
and monster stats. Path of Exile and its game assets belong to
[Grinding Gear Games](https://www.grindinggear.com/).
