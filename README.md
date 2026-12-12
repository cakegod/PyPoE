# PyPoE

Read Path of Exile game data, export tables and wiki pages, or review changes
to [PoE2Wiki](https://www.poe2wiki.net/).

## Try it offline

From this checkout, install PyPoE in a Python 3.11+ virtual environment.
If you use [uv](https://docs.astral.sh/uv/), you can skip installation and
use `uv run --locked pypoe` for the commands below.

```sh
python -m pip install .
pypoe data uniques hail
pypoe export unique Widowhail
```

The first command after installation finds matching names. The second prints
a wiki infobox. Both use a bundled [PoE2DB](https://poe2db.tw/us/Unique_item)
snapshot, so you can try them without a game installation or wiki account.
The snapshot may lag behind the game.

## Work with game data

Run `pypoe gem` to see the default PoE 2 build and the exact download command.
Replace `BUILD` below with a dotted build number. For PoE 1, add `--game 1`
to the download and table commands and omit `--patch` from `data tables`.

```sh
pypoe data download BUILD
pypoe data tables Item --patch BUILD
pypoe export table ItemClasses --patch BUILD --objects -o items.json
pypoe gem export "Ice Nova" --patch BUILD
```

- A download without a build looks up the live PoE 2 version. Use the same
  explicit build throughout to reproduce an export. Verify a local copy with
  `pypoe data download BUILD --check`.
- Already have the files? Use `--data-dir DIR` to read a local game folder or
  cache. For PoE 2, table exports read the build from the cache manifest or
  versioned folder. Supply `--patch BUILD` with `--data-dir` for unversioned
  files, which otherwise use the base layout.
  Run `pypoe settings` to see your saved paths and language.
- For Parquet, install with `python -m pip install ".[parquet]"` and use
  `--format parquet -o DIR` with `export table`.

## Review a wiki change

```sh
pypoe update preview "Short Bow" -o edits.json
```

This reads the article, downloads missing game data and prints a diff.
The saved plan lets you review the proposed edits before publishing.
See [updating PoE2Wiki](docs/guides/release.md) for publication and recovery,
or [checking PoE 2 gems](docs/guides/poe2-skill-rendering.md) for variant,
progression and artwork checks.

## Find your way around

Run `pypoe` for the main commands or `pypoe help export table` for examples.
Use `-q` to hide progress on stderr and `--debug` for a traceback.
`python -m PyPoE` runs the same CLI.

For tab completion in Bash, run `source <(pypoe --completion bash)`.
Use `pypoe --completion zsh`, `fish` or `powershell` to print the script for
your shell.

[Contributing and testing](CONTRIBUTING.md) · [License](LICENSE)
