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
| Review and update an existing PoE 2 base-item article | `pypoe update` |
| Export a PoE 2 gem infobox and its art | `pypoe export gem NAME --patch BUILD -o DIR` |
| Audit all named PoE 2 gems | `pypoe export gem-audit --patch BUILD -o audit.json` |
| Try an export without downloading game data | `pypoe export unique Widowhail` |
| Download data for a specific build | `pypoe data download BUILD` |
| See your settings | `pypoe settings` |

`update` shows a diff before asking to publish and defaults to **No**. It uses
ordinary wiki editing permissions and a MediaWiki Bot Password, not server
access. See the [patch-day runbook](docs/guides/release.md) for previews and
saved plans.

## Local exports

Replace `BUILD` with the exact dotted build number you want to use.

```bash
pypoe data download BUILD
pypoe export gem "Falling Thunder" --patch BUILD -o falling-thunder
pypoe export source Metadata/Items/Gems/SkillGemFallingThunder --patch BUILD -o source.json
pypoe data tables ItemClasses
pypoe export table ItemClasses BaseItemTypes --patch BUILD -o tables.json
pypoe export table ItemClasses --patch BUILD --format parquet -o tables
pypoe export all --patch BUILD --output-dir pages
```

`export` never edits the wiki. Gem packages can fetch missing same-build
bundles from GGG’s official CDN. With no explicit
source it uses your configured local data or a local cache. The cache holds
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
