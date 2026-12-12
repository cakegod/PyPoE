# PyPoE 2.0

PyPoE exports Path of Exile game data and prepares reviewed edits to
[PoE2Wiki](https://www.poe2wiki.net). You don't need a game installation or a
wiki account to try it.

Install into a Python 3.11+ environment:

```bash
python -m pip install 'PyPoE @ git+https://github.com/Project-Path-of-Exile-Wiki/PyPoE.git'
```

| Task | Command |
| --- | --- |
| Review an existing PoE 2 base-item article | `pypoe update preview "Short Bow" -o edits.json` |
| Export a PoE 2 gem infobox and its art | `pypoe gem export NAME -o DIR` |
| Audit all named PoE 2 gems | `pypoe gem check` |
| Try an export without downloading game data | `pypoe export unique Widowhail` |
| Download data for a specific build | `pypoe data download BUILD` |
| See your settings | `pypoe settings` |

`update preview` never publishes. Read the diff, then use `pypoe update publish edits.json`
only if you approve the saved changes. Publishing requires ordinary wiki editing
permissions and a MediaWiki Bot Password. See the [patch-day runbook](docs/guides/release.md).

## Command conventions

- Run a command with `--help` for a working example. Use `--quiet` to hide progress.
- Use `-o FILE` to save a result. For separate page files, use `--split -o DIR`.
- Select pages by exact name, `--id ID`, `--rows START STOP` (exclusive stop), or `--all`.
  Snapshot uniques and map items accept names or `--all`.
- `pypoe settings get language` prints just the value. Change it with
  `pypoe settings set language French` or restore it with `pypoe settings unset language`.

## PoE 2 gems

All `gem` commands use **1.0.0.1** unless you explicitly pass `--patch BUILD`.
The client records are authoritative. PyPoE never substitutes a different cached build.

```bash
pypoe data download 1.0.0.1                 # Once, if not already cached
pypoe gem check                             # Summary only; add -o audit.json for details
pypoe gem inspect "Ice Nova"                # Raw client records as JSON
pypoe gem export "Ice Nova"                 # Offline wikitext on stdout
pypoe gem export "Ice Nova" -o ice-nova     # New directory with infobox, art and manifest
```

Use the exact metadata ID instead of a name if there are multiple matches.
Only the art package may fetch missing bundles from GGG’s official CDN. None of
these commands edits the wiki. Run `pypoe gem` to see the available tasks.

## Local exports

Replace `BUILD` with the exact dotted build number you want to use.

```bash
pypoe data download BUILD
pypoe data tables ItemClasses
pypoe export table ItemClasses BaseItemTypes --patch BUILD -o tables.json
pypoe export table ItemClasses --patch BUILD --format parquet -o tables
pypoe export all --patch BUILD -o pages
```

`export` never edits the wiki. With no explicit
source it uses your configured local data or the local cache (PoE 2: `1.0.0.1`). The cache holds
client data, not finished pages: each export reads the files it needs and
renders fresh output. Use `--patch` for
an exact build in the default cache or `--data-dir` for an installation or
custom cache. Add `--game 1` where a command supports both games. `data download
BUILD --check` verifies a cache without downloading. Parquet needs the `parquet`
installation extra. `export unique` uses a bundled snapshot, not current patch data.

Run `pypoe --help`, `pypoe export --help` or `pypoe data --help` to find the
remaining tasks. Use `--config PATH` for a separate settings file and `--debug`
for detailed data diagnostics and tracebacks. `python -m PyPoE` runs the same CLI. PyPoE 2.0 installs **one**
command; the old launchers and command spellings are not available. Local
builders remain available, but broad bot publishing, page creation and cache
purges are not part of the reviewed `update` workflow.

For the PoE 2 item and skill render contract and sandbox pilot, see the
[gem rendering guide](docs/guides/poe2-skill-rendering.md).

See the [development guide](docs/guides/development.md) or
[CONTRIBUTING.md](CONTRIBUTING.md).
