# PyPoE - Wiki Fork

Collection of Python Tools for [Path of Exile](https://www.pathofexile.com/).

As of Aug 2021, the PoE Wiki project had forked from [RePoE](https://github.com/brather1ng/RePoE) which itself was a fork of the discontinued [OmegaK2/PyPoE](https://github.com/OmegaK2/PyPoE) repo and exists solely to keep the [Community Wiki](https://poewiki.net) updated. The tooling in here serves to help with datamining efforts for Path of Exile and as a result any development and contributions are welcome and encouraged. Please chat to us on [Discord](https://discord.gg/nbfFuznJGk) `#tools-dev` channel or leave us a issue here on the repository.



## Source layout

The installed package remains `PyPoE`. New code should use the current names:

| Directory | What's there |
| --- | --- |
| `PyPoE/cli/` | Console, configuration, and command entry points |
| `PyPoE/table_export/` | Table export and JSON output |
| `PyPoE/wiki/` | Shared wiki operations and `poe1/` and `poe2/` builders, commands, and publishers |
| `PyPoE/game/storage/` | Bundles, GGPK archives, filesystem access, and patch-server storage |
| `PyPoE/game/formats/` | Game file formats, including DAT tables, translations, and passive graphs |
| `PyPoE/game/schemas/` | Schema definitions, PoE 1 versions under `poe1/`, the PoE 2 schema, and the generator |
| `PyPoE/game/constants/` and `simulation/` | Game enums and simulation helpers |
| `PyPoE/resources/` | Bundled wiki data, organized by game |
| `PyPoE/support/` and `legacy_ui/` | General utilities and the optional legacy desktop UI |
| `tests/unit/`, `tests/integration/`, `tests/live/` | Unit tests, workflows, and opt-in network tests |
| `tools/`, `docs/guides/`, `docs/history/` | Operational scripts, current guides, and historical reports |

Use `uv sync --locked` from the checkout before running tools or tests. The
published CLI names have not changed. Former Python import paths still resolve
through a compatibility bridge, but use the feature-based paths above in new
code. For example, `PyPoE.poe.file.dat` becomes `PyPoE.game.formats.dat`, and
`PyPoE.cli.exporter.poe2wiki.parsers.item` becomes
`PyPoE.wiki.poe2.items`.

## How does this work?

Each new Path of Exile league has an updated game data file, which has to be parsed out and mined for information about the items, monsters, league mechanics and changes to the core and secondary/tertiary game mechanics which then need to make their way into the [PoE Wiki](https://www.poewiki.net).

These tools rely on specification files which are able to parse and read the `*.dat` files contained in the main game data file in order to determine what type of data holds what value at any given time and how to translate this into a format the Wiki can understand. These change patch to patch and have to be updated.

More detailed docs: [http://omegak2.net/poe/PyPoE/](http://omegak2.net/poe/PyPoE/)


## Overview

* Library toolkit for programmers (PyPoE/poe)
* UI based on Qt for browsing the game files (currently not working) -- marked for deprecation
* CLI interface for extracting/exporting data (for the wiki, more TBD)

## Getting Started

1. Install:

    - [uv](https://docs.astral.sh/uv/getting-started/installation/)
    - Python 3.11 or newer. uv can install Python for you; CI tests 3.11 through
      3.15 and the container uses 3.15.

2. Clone:

    `git clone https://github.com/Project-Path-of-Exile-Wiki/PyPoE`

3. Setup from the checkout:

    ```sh
    uv python install 3.15
    uv sync --locked --python 3.15
    uv run --locked pre-commit install --hook-type pre-commit --hook-type pre-push
    ```

    Use `uv run --locked` before commands, or activate `.venv` for the examples
    below (`source .venv/bin/activate` on bash/zsh, `source .venv/bin/activate.fish`
    on fish, or `.venv\Scripts\Activate.ps1` on PowerShell).

4. Testing:

    `uv run --locked pytest -q` runs the fast, offline suite in CI. Use
    `uv run --locked pytest -q -m slow` for the full-table specification checks
    and set `PYPOE_DATA_DIR` to a game data cache. Use
    `uv run --locked pytest -q -m live` to opt in to patch-server tests.

    Parser property tests use Hypothesis and are part of the offline suite.
    `uv run --locked --extra parquet ty check` checks the entire repository,
    including tests, tools, generated schemas, and archived UI. PyArrow is
    installed for type checking, not required for normal use. The tracked
    `.quality/ty-baseline.json` allows known diagnostics only; new errors and
    warnings fail CI and the pre-push hook. To shrink the baseline after fixing
    existing errors, run the same command with `--update-baseline` and review
    the diff. Don't refresh it to silence new errors.

    `uv run --locked ruff check .` runs linting. Use `ruff check --fix .`
    for safe auto-fixes and `ruff format .` for formatting. CI and commit hooks
    check rather than rewriting files. Archived Qt UI remains excluded from
    Ruff, but not from type checking.

    Do not use `typing.Any` to silence an error. Give internal data a concrete
    type (for example a `TypedDict` for builder inputs or a `Protocol` for a
    stream). Start with `object` only for untrusted or heterogeneous inputs,
    and narrow before operating on them. Ruff requires complete signatures
    in the typed modules listed in `pyproject.toml`.

    Convert CLI namespaces and on-disk dictionaries at the boundary. The
    fetcher passes a `FetchRequest` and `CacheManifest`; table writers consume
    an `ExportPlan` and `LoadedTable`; wiki selectors use `RowWindow` and
    `ColumnPattern`. Keep JSON and binary formats at the edge instead of
    passing their raw shapes through the application.
    `uv run --locked --extra parquet pytest -q tests/integration/test_parquet_export.py`
    runs the optional Parquet export tests with PyArrow installed.

5. Updating the specification from the source-of-truth schema:

    - Update the generated schema:\
    `pypoe_schema_import -a stable`

    - Use the generated schema by default:\
    `pypoe_exporter config set version GENERATED`

    - Column aliases can be edited in `PyPoE/game/schemas/generator/virtual_fields.py`

6. Running:

    - Configure output directory:\
    `pypoe_exporter config set out_dir ../out/`

    - Configure temp directory (images will be output here):\
    `pypoe_exporter config set temp_dir ../tmp/`

    - Configure ggpk path:\
    `pypoe_exporter config set ggpk_path '.../Path of Exile/'`

    - Perform dry run:\
    `./export.bash --threads 30 -u <wiki-username> -p <wiki-password> --dry-run`

    - Check exported data in the output directory, especially the `./diff/` subdirectory which will show all changes that would made to the wiki

    - Update the wiki (Caution! Updates the live site!):\
    `./export.bash --threads 30 -u <wiki-username> -p <wiki-password> --export`

7. Building and upgrading dependencies

    - Build a source distribution and wheel with `uv build`. Install the wheel
      in another environment with `python -m pip install dist/*.whl`.
    - To refresh dependencies, run `uv lock --upgrade` and commit `uv.lock`
      with any `pyproject.toml` changes. Use `uv lock --upgrade-package NAME`
      to update one package. On Python 3.11, uv keeps NumPy on the compatible
      2.4 series; newer interpreters get 2.5.
    - Keep the Ruff version in `pyproject.toml` and `.pre-commit-config.yaml`
      in sync. The ty version is pinned while its baseline format is in preview. `pyooz` is still required: Brotli and other general-purpose
      codecs cannot decode the game's Oodle bundles.

8. Running in docker

    - Build the docker image with:\
    `docker build . -t pypoe`

    - Run a command within the docker image:\
    `docker run pypoe pypoe_exporter wiki items item name "Silver Flask" --print`

    - Run the full export script:\
    `docker run pypoe ./export.bash --threads 30 -u <wiki-username> -p <wiki-password> --dry-run`

    - Mount a volume within the docker (for instance you could mount a local directory to /pypoe/out to save exporter output,
      or mount your local code to the PyPoE module location to test local changes without rebuilding the docker image):\
    `docker run -v "$PWD"/out:/pypoe/out -v "$PWD"/PyPoE:$(docker run pypoe python -c "import PyPoE; print(PyPoE.__path__[0])") pypoe ./export.bash --write`

    - The image reads game content from patchcdn.pathofexile.com by default. To mount your local ggpk dir you will need to
      open a shell and configure pypoe before running your commands:
    ```
    docker run -v /path/to/ggpk:/ggpk_path -it pypoe bash
    pypoe_exporter config set ggpk_path /ggpk_path
    pypoe_exporter setup perform
    # ...
    ```

## Setting up on VSCode

VSCode has some great integrations with all this tooling. In order for you to benefit from them, please ensure you adjust your settings to the following..

### VSCode Extensions

- Python
- Ruff
- Pylance

### VSCode `user-settings.json`
..Activated by `CTRL(CMD) + SHIFT + P` and by typing `> Open user settings (JSON)`. Ensure you have the below in your settings JSON.
```json
    ...
    "[python]": {
        "editor.defaultFormatter": "charliermarsh.ruff",
        "editor.formatOnSave": true,
        "editor.codeActionsOnSave": {
            "source.organizeImports.ruff": "explicit",
            "source.fixAll.ruff": "explicit"
        },
    },
    "editor.formatOnSave": true,
    ...
```

## Common problems & advisory
--------
* **GUI code**: UI will be reworked for bundle support and is not functional at the moment

* **Running on Windows**: On Windows 10 machines there seems to a be bug in the Python installation that prevents arguments being passed to the command line interface; you can identify this issue if you get a "help" listing if you supplied more then 1 argument. See [this on stack overflow](https://stackoverflow.com/questions/2640971/windows-is-not-passing-command-line-arguments-to-python-programs-executed-from-t) for possible solutions

* **Merging older branches**: merging branches created before the repository was formatted will result in a lot of merge conflicts. The following process can help to reduce conflicts:
```
# merge the last commit before the repository was formatted
git merge 0f61251e463b3a43780a0e019e008c9ab0cdd35a

# run the formatter on the merged code and create a new commit:
uv run --locked pre-commit run --all-files
git commit -am 'format all'

# merge with the formatted commit
git merge 1319a525c2f165c6b0f9f389717e8bce35e00083

# merge with the target branch
git merge dev
```


## Further Reading

* [Exporting data for the wiki](https://github.com/Project-Path-of-Exile-Wiki/PyPoE/wiki/PyPoE-101:-Item-exporting)
* [Contribution guide](../../CONTRIBUTING.md)


## Credits - People
--------
* [Grinding Gear Games](http://www.grindinggear.com/) - they created many of the file formats and [Path of Exile](https://www.pathofexile.com/) obviously, so do not reuse their files anywhere without their permission and support them if you are able to :)
* [OmegaK2](https://github.com/OmegaK2) - Original developer of PyPoE
* [brather1ng](https://github.com/brather1ng) - For the updated fork
* [Chriskang](http://pathofexile.gamepedia.com/User:Chriskang) and the original [VisualGGPK2](http://pathofexile.gamepedia.com/User:Chriskang/VisualGGPK2)
* [chuanhsing](https://www.reddit.com/u/chuanhsing) ([poedb](http://poedb.tw/us/index.php)) for helping with meaning of certain specification values and retrieving monster stats


## Credits - Libraries
-------
* [pyside2](https://wiki.qt.io/Qt_for_Python) ([pypi](https://pypi.org/project/PySide2/))
* [configobj](https://configobj.readthedocs.io/) ([pypi](https://pypi.org/project/configobj/))
* colorama ([pypi](https://pypi.org/project/colorama/))
* sphinx ([pypi](https://pypi.org/project/sphinx/))
* pytest ([pypi](https://pypi.org/project/pytest/))
* PyOpenGL ([pypi](https://pypi.org/project/PyOpenGL/))
* tqdm ([pypi](https://pypi.org/project/tqdm/))
* graphviz ([pypi](https://pypi.org/project/graphviz/))
* mwclient ([pypi](https://pypi.org/project/mwclient/))
* mwclientparserfromhell ([pypi](https://pypi.org/project/mwparserfromhell/))
* rapidfuzz ([pypi](https://pypi.org/project/rapidfuzz/))
* [Pillow](https://python-pillow.org/) ([pypi](https://pypi.org/project/Pillow/))
* pyooz ([pypi](https://pypi.org/project/pyooz/))
