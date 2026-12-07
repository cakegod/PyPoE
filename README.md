# PyPoE (Wiki fork)

PyPoE reads game files from [Path of Exile](https://www.pathofexile.com/) and Path of Exile 2. The Community Wiki uses it to extract data such as item stats, skills, monsters, and areas. The exporter can print wiki markup, save it to disk, or publish it to the wiki.

## Print one item

Install [Python 3](https://www.python.org/downloads/) (3.11 or later) and [Poetry](https://python-poetry.org/docs/#installation). In a Bash shell, clone the repo and install its dependencies:

```bash
git clone https://github.com/Project-Path-of-Exile-Wiki/PyPoE
cd PyPoE
poetry install
```

Create and configure the two directories the exporter requires, even when it only prints to the terminal:

```bash
mkdir -p out temp
poetry run pypoe_exporter config set out_dir ./out
poetry run pypoe_exporter config set temp_dir ./temp
```

PyPoE saves these settings between runs. By default it looks for a local game installation, then falls back to the game's patch service.

### Path of Exile 1: Silver Flask

```bash
poetry run pypoe_exporter config set version GENERATED
poetry run pypoe_exporter setup perform
poetry run pypoe_exporter wiki items item name "Silver Flask" --print
```

The exporter loads several game tables before looking up the item. Downloading and reading them can take a few minutes. It prints a wiki infobox in plain text. Here is an excerpt:

```text
{{Item
|name                                    = Silver Flask
|class_id                                = UtilityFlask
|flask_duration                          = 6
|charges_max                             = 60
|charges_per_use                         = 40
}}
```

Use `--write` in place of `--print` to save the result as `out/item_Silver Flask.txt`. Both modes work without a wiki account.

### Path of Exile 2: Lesser Life Flask

Refresh the PoE 2 schema before trying this example with current game data. The first command rewrites the PoE 2 schema file in your checkout. The `POE2` setting selects that schema and controls automatic discovery; choosing the `poe2wiki` command alone does not switch the data source.

```bash
poetry run pypoe_schema_import --poe2 -a poe2
poetry run pypoe_exporter config set version POE2
poetry run pypoe_exporter setup perform
poetry run pypoe_exporter poe2wiki items item name "Lesser Life Flask" --print
```

The checked-in PoE 2 schema can fail on `Mods.dat64` while loading `BaseItemTypes.datc64`. With the refreshed schema, the export may print schema warnings before the infobox:

```text
{{Item
|name                                    = Lesser Life Flask
|class_id                                = LifeFlask
|flask_life                              = 50
|flask_duration                          = 3
|charges_max                             = 60
|charges_per_use                         = 10
}}
```

If a freshly generated schema still fails, see [Updating the schemas](#updating-the-schemas).

### Use a specific game installation

Set `ggpk_path` to the game directory before running the example for that game:

```bash
poetry run pypoe_exporter config set ggpk_path "/path/to/Path of Exile"
```

If you switch games, update that path or clear it with `poetry run pypoe_exporter config set ggpk_path ""` to restore automatic discovery.

## Batch exports and wiki updates

`export.bash` runs one or more exporters. Pass a name such as `items` to limit the run; leaving the name out runs every exporter. Use `poetry run -- ./export.bash --help` for the full list.

```bash
poetry run -- ./export.bash items --write
```

`--write` saves files locally. Wiki maintainers can use `--dry-run` to compare against the wiki and review the resulting files under `out/diff/`. A dry run signs in to the wiki without publishing edits.

```bash
poetry run -- ./export.bash items --dry-run
```

After reviewing the diff, use `--export` in place of `--dry-run` to publish. **`--export` edits the live wiki.** The script prompts for credentials if you omit them; the current password prompt echoes what you type. For PoE 2, add `--poe2` and make sure the schema and game path are already set for PoE 2.

See the wiki team's [item-exporting guide](https://github.com/Project-Path-of-Exile-Wiki/PyPoE/wiki/PyPoE-101:-Item-exporting) for more about this workflow.

## Updating the schemas

A schema describes the columns in the game's `.dat` tables. A game patch can change those columns, in which case PyPoE may fail before it reaches the item or other record you asked for.

These commands download the current upstream schema and regenerate the corresponding Python file in the checkout. Run only the command for the game you are updating, and review the diff before using it for an export.

```bash
# PoE 1: updates the GENERATED schema
poetry run pypoe_schema_import -a stable

# PoE 2: updates the POE2 schema
poetry run pypoe_schema_import --poe2 -a poe2
```

Column aliases and virtual fields live in [`virtual_fields.py`](PyPoE/poe/file/specification/generation/virtual_fields.py). A new upstream schema may still need changes there or in the exporter.

## Development

The Python library is in [`PyPoE/poe`](PyPoE/poe), with [reference docs](docs/source/index.rst) in the repo. The old Qt file browser is currently nonfunctional. See the [contribution guide](CONTRIBUTING.md) for branch and pull request conventions.

```bash
poetry run pre-commit install
poetry run pytest -s -v .
```

Installing the Git hooks is optional. The test suite currently stops during collection because the item parser test references `_SKILL_ID_TO_PROJECTILE_MAP`, which no longer exists on `ItemsParser`.

If you use VS Code, select the project's Poetry interpreter. The Python and Pylance extensions provide Python editing support. Black Formatter, isort, and Flake8 match the tools configured in this repo.

### Install PyPoE in another project

Run `poetry build` in the PyPoE checkout. In the other project's environment, install the resulting wheel with `python -m pip install /path/to/PyPoE/dist/<wheel-filename>`, replacing `<wheel-filename>` with the actual `.whl` file.

## Docker

The [Dockerfile](Dockerfile) creates `/pypoe/out` and `/pypoe/temp`. Set the game version in the same container that runs the exporter:

```bash
docker build -t pypoe .
docker run --rm pypoe bash -c '
  pypoe_exporter config set version GENERATED &&
  pypoe_exporter setup perform &&
  pypoe_exporter wiki items item name "Silver Flask" --print
'
```

To keep exported files, mount a host directory at `/pypoe/out`. To read a local game installation, mount the game directory and set `ggpk_path` to its path inside the container before running setup.

```bash
mkdir -p out
docker run --rm \
  -v "$PWD/out:/pypoe/out" \
  -v "/path/to/Path of Exile:/game:ro" \
  pypoe bash -c '
    pypoe_exporter config set version GENERATED &&
    pypoe_exporter config set ggpk_path /game &&
    pypoe_exporter setup perform &&
    pypoe_exporter wiki items item name "Silver Flask" --write
  '
```

The build can finish after logging `The requested command export does not exist`. Poetry 2 needs the export plugin for that step. When it is missing, the subsequent wheel install resolves dependencies without using `poetry.lock`.

## Credits

The [Community Wiki](https://poewiki.net) forked [RePoE](https://github.com/brather1ng/RePoE) in August 2021. RePoE was a fork of the original [OmegaK2/PyPoE](https://github.com/OmegaK2/PyPoE). For questions and contributions, visit `#tools-dev` on [Discord](https://discord.gg/nbfFuznJGk) or open an issue.

- [Grinding Gear Games](http://www.grindinggear.com/) created the games and many of the file formats. Ask for permission before reusing their files.
- [OmegaK2](https://github.com/OmegaK2) wrote the original PyPoE; [brather1ng](https://github.com/brather1ng) maintained RePoE.
- [Chriskang](http://pathofexile.gamepedia.com/User:Chriskang) wrote the original [VisualGGPK2](http://pathofexile.gamepedia.com/User:Chriskang/VisualGGPK2).
- [chuanhsing](https://www.reddit.com/u/chuanhsing) ([poedb](http://poedb.tw/us/index.php)) helped interpret schema values and retrieve monster stats.

PyPoE has used [PySide2](https://wiki.qt.io/Qt_for_Python), [configobj](https://pypi.org/project/configobj/), [colorama](https://pypi.org/project/colorama/), [Sphinx](https://pypi.org/project/sphinx/), [pytest](https://pypi.org/project/pytest/), [PyOpenGL](https://pypi.org/project/PyOpenGL/), [tqdm](https://pypi.org/project/tqdm/), [graphviz](https://pypi.org/project/graphviz/), [mwclient](https://pypi.org/project/mwclient/), [mwparserfromhell](https://pypi.org/project/mwparserfromhell/), [rapidfuzz](https://pypi.org/project/rapidfuzz/), [pydds](https://pypi.org/project/pydds/), and [pyooz](https://pypi.org/project/pyooz/).
