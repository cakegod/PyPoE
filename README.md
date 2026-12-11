# PyPoE

PyPoE reads Path of Exile game data, exports tables to JSON or Parquet, and
builds pages for [poe2wiki.net](https://www.poe2wiki.net). You don't need a game
installation or a wiki account to get started.

## Quick start

Requires Python 3.11 or newer. Install into your Python environment:

```bash
python -m pip install 'PyPoE @ git+https://github.com/Project-Path-of-Exile-Wiki/PyPoE.git'
pypoe unique Widowhail
```

`unique` prints a wiki template from the bundled snapshot. It needs no game
files or account, makes no network requests, and does not edit the wiki.
From a checkout, use `uv run pypoe` instead of `pypoe` (for example,
`uv run pypoe unique Widowhail`). `python -m PyPoE` is also supported.

## Export a gem, item, or table

```bash
pypoe fetch --poe2                           # once, if you don't have local data
pypoe gem "Falling Thunder"                   # Skill wikitext: Melee, Projectile, quality, and levels
pypoe item "Falling Thunder" -o falling-thunder.wiki  # full Item template for the wiki
pypoe table ItemClasses -o item-classes.json  # a game table as JSON
```

The short commands default to PoE 2 and print the export to stdout. Use
`-o FILE` to save instead, or `--quiet` to hide progress and warnings. They
never publish. `gem` accepts an in-game name or internal gem effect ID. A
multi-word name can be quoted or typed as-is; each command takes one name.
Use `pypoe --help` to see the commands and `pypoe gem --help` (or any
other command's `--help`) for examples and options.

For a table-only download, run `pypoe fetch --poe2 --tables ItemClasses`.
For gems and items, fetch without `--tables`; they need more than one table.
To find a table name, use `pypoe dat list --poe2 ItemClass`. Append `--check`
to a fetch command to verify the cache without downloading. `fetch` without
`--poe2` still selects PoE 1; export its tables with `pypoe table TABLE --poe1`.

| Data source | How to select it |
| --- | --- |
| Latest local patch | Automatically discovered when no directory or patch is specified. |
| A specific cached patch | `pypoe gem Fireball --patch VERSION` |
| An installation, extracted `Data`, or custom cache | Use `--data-dir DIR`. For `fetch --cache DIR`, pass `DIR/VERSION` as the data directory. |
| A directory to reuse | `pypoe config set poe2_data_dir DIR` for PoE 2, or `pypoe config set ggpk_path DIR` for PoE 1. |

Use the same patch when joining table references across exports. For multiple
tables or non-default formats, see `pypoe dat --help`.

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
