# PyPoE

PyPoE reads Path of Exile game data and builds wiki pages. This fork is used
for [poe2wiki.net](https://www.poe2wiki.net). Offline exports do not contact the wiki. A live diff reads wiki pages;
publishing is a separate operation.

## Install

Python 3.11 or newer is required.

```bash
python -m pip install "git+https://github.com/Project-Path-of-Exile-Wiki/PyPoE.git"
```

This installs `pypoe_exporter`, `pypoe_fetch`, and `pypoe_schema_import`.
For a development checkout, use `uv sync --locked` and run commands with
`uv run --locked`.

## Fetch a patch

```bash
pypoe_fetch --poe2 --patch 0.5.5.10
```

The cache is written to `.cache/pypoe2/0.5.5.10` in the current directory. The
PoE 2 exporters find this cache automatically. Use `--cache PATH` for another
location.

## Export tables to Parquet

From a checkout, install the optional Parquet support and export one file
per table. This uses the same game path and schema settings as `dat json`.

```bash
uv sync --locked --extra parquet
uv run --locked --extra parquet pypoe_exporter dat parquet out --files ItemClasses.dat
```

In DuckDB, for example:

```sql
SELECT _rowid, Id FROM read_parquet('out/ItemClasses.parquet') LIMIT 10;
```

`_rowid` is the table's zero-based row index. The other columns are raw DAT
fields; references stay numeric, and lists stay lists. Join references only
between tables from the same game version and patch. JSON export is unchanged.

## Run a dry run

```bash
pypoe_exporter poe2wiki all --wiki-dry-run \
  --wiki-titles poe2wiki_titles.json
```

This runs every working builder in one process, prints one summary, and makes
no wiki connection. `--wiki-titles` is the title snapshot from the last
release; it supplies the created and updated columns. Without it, the command
prints `-` for those two columns. The separate builders are also available;
run `pypoe_exporter poe2wiki --help` for the list.

## Check the install

```bash
pypoe_exporter config
pypoe_exporter --help
```

`config` shows the config file, its values, and any missing values. Exit code
`0` means success, `1` means a data or config problem, and `2` means wrong
usage. Add `--debug` before the command to show a traceback on failure.

The legacy `export.bash --poe2 --cache` combination is not supported: PoE 2 dry runs never purge pages. Use the `poe2wiki all` command above for an offline run.

## More

- [Release-day runbook](docs/guides/release.md)
- [PoE 2 dry-run evidence](docs/history/poe2-dryrun.md)
- [Ascendancy builder](docs/guides/poe2-ascendancy-builder.md)
- [Development guide and source layout](docs/guides/development.md#source-layout)
- [Contributing](CONTRIBUTING.md)
