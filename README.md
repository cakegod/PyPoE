# PyPoE

PyPoE reads Path of Exile game data, exports tables to JSON or Parquet, and
builds pages for [poe2wiki.net](https://www.poe2wiki.net). You don't need a game
installation or a wiki account to get started.

## Install and try it

Requires Python 3.11 or newer. Install into your Python environment:

```bash
python -m pip install 'PyPoE @ git+https://github.com/Project-Path-of-Exile-Wiki/PyPoE.git'
pypoe --version
pypoe --quiet poe2wiki uniques --name Widowhail --print
```

The last command prints one page from the bundled unique-item snapshot. It
makes no network requests and writes nothing. Use `pypoe --help` to explore,
or `pypoe COMMAND --help` for the options and examples for a command.

From a source checkout, run `uv sync --locked` and prefix the commands with
`uv run --locked`, e.g. `uv run --locked pypoe --help`. You can also use
`python -m PyPoE` if the `pypoe` launcher isn't on your `PATH`.

## Export your first game table

Run these in the same directory. This downloads only the bundles needed for
`ItemClasses` and writes the result to `out/itemclasses.json`:

```bash
pypoe fetch --poe2 --patch 0.5.5.10 --tables ItemClasses
pypoe dat json out/itemclasses.json --poe2 --patch 0.5.5.10 --files ItemClasses
```

`fetch` defaults to PoE 1; pass `--poe2` on both commands for PoE 2. To find a
table name before fetching it, run `pypoe dat list --poe2 ItemClass`. This
searches the schema, not what you've downloaded. To verify an existing cache
without a network request, add `--check` to the same fetch command. If the
check fails, run it again without `--check` to repair the cache.

| Data source | How to select it |
| --- | --- |
| A patch in the default cache | `--patch VERSION` selects that patch. Without it, an unconfigured exporter looks for the newest local patch in `.cache/pypoe2` or `.cache/pypoe`. |
| An installation, extracted `Data`, or custom cache | Use `--data-dir PATH`. For a custom `fetch --cache PATH`, point `--data-dir` at `PATH/VERSION`, not the cache parent. |
| One directory you use often | `pypoe config set poe2_data_dir PATH` for PoE 2, or `pypoe config set ggpk_path PATH` for PoE 1. |

`--patch` and `--data-dir` override automatic discovery and saved paths for
that run only. Neither option downloads data. Use the same patch when joining
table references across exports.

### Export to Parquet

Install with the `parquet` extra and export one file per table:

```bash
python -m pip install 'PyPoE[parquet] @ git+https://github.com/Project-Path-of-Exile-Wiki/PyPoE.git'
pypoe dat parquet out --poe2 --patch 0.5.5.10 --files ItemClasses
```

From a checkout, use `uv sync --locked --extra parquet` and
`uv run --locked --extra parquet pypoe …` instead. To query the result in DuckDB:

```sql
SELECT _rowid, Id FROM read_parquet('out/ItemClasses.parquet') LIMIT 10;
```

`_rowid` is the table's zero-based row index. References stay numeric and lists
stay lists. JSON and Parquet create output directories as needed and replace
existing output files with the same name.

## Preview wiki pages

For a full PoE 2 dry run, fetch without `--tables`, then run all supported
builders. This never contacts or writes to the wiki:

```bash
pypoe fetch --poe2 --patch 0.5.5.10
pypoe fetch --poe2 --patch 0.5.5.10 --check
pypoe poe2wiki --patch 0.5.5.10 all
```

Stop if `--check` fails. `all` prints a summary and discards the rendered pages;
add `--wiki-titles FILE` to count which titles are new or already exist in a
release snapshot. Use `pypoe poe2wiki --help` for individual builders. A live
diff reads the wiki; publishing is a separate, explicit operation.

## Settings and troubleshooting

- `pypoe config` shows the config file, defaults, and any invalid settings.
  `pypoe config unset KEY` restores a default. Only setting, unsetting, and
  legacy workspace setup change the config file.
- To use a separate config file, put `--config PATH` before the command.
- Exit codes: `0` success, `1` data/config/operation failure, `2` invalid command
  usage, `130` interrupted. Put `--debug` before the command for a traceback.
- Existing `pypoe_exporter`, `pypoe_fetch`, and `pypoe_schema_import` commands
  are still available. They correspond to `pypoe` export commands, `pypoe fetch`,
  and `pypoe schema`. `pypoe schema` requires an explicit `--output` path.

See the [release-day runbook](docs/guides/release.md), the
[development guide](docs/guides/development.md), or [CONTRIBUTING.md](CONTRIBUTING.md).
