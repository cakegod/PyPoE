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

## Exercise a reader

This export uses the [small PoE 1 fixture](tests/fixtures/minimal_data/README.md)
and works without a game install.

```sh
uv run --locked pypoe export table ItemClasses --game 1 --schema generated --data-dir tests/fixtures/minimal_data -o items.json
```

To test against full tables, set `PYPOE_DATA_DIR` to the game data directory
containing `Bundles2/_.index.bin` and run `uv run --locked pytest -q -m slow`.
Keep tests that only need a small input independent of a local cache.

## Update a data source

- **DAT schemas.** Generate a candidate from
  [dat-schema](https://github.com/poe-tool-dev/dat-schema) with
  `uv run --locked pypoe data schema --game 1 --adapt-version stable -o candidate.py`.
  Check the layout against the target client before replacing a bundled schema.
  Column aliases live in [virtual_fields.py](PyPoE/game/schemas/generator/virtual_fields.py).
- **PoE 2 uniques.** Client tables alone do not link every unique to its base,
  mods and flavour text. To refresh the PoE2DB snapshot, run
  `uv run --locked python tools/release/fetch_unique_snapshot.py --cache .cache/poe2db-new --out candidate.json`.
  Choose a fresh cache to fetch new HTML. Review errors and compare
  `pypoe export unique Widowhail --snapshot candidate.json` with the bundled
  export before replacing the [snapshot](PyPoE/resources/poe2/poe2db_uniques.json).
- **Wiki changes.** Use the [review guide](docs/guides/release.md) to compare
  proposed edits without publishing. Test publishing code against a fake wiki.

## Credits

[OmegaK2](https://github.com/OmegaK2/PyPoE) created PyPoE.
[brather1ng](https://github.com/brather1ng/RePoE) and the community wiki
maintained subsequent forks. Thanks to Chriskang for VisualGGPK2 and to
chuanhsing of [PoEDB](https://poedb.tw/) for help interpreting schema values
and monster stats. Path of Exile and its game assets belong to
[Grinding Gear Games](https://www.grindinggear.com/).
