# Export from the command line

For a numbered menu, [open the guide](../../README.md#make-your-first-draft).
These examples use short commands for repeat work.

## Set up the command

Open a terminal in the folder containing `pyproject.toml`. With
[uv](https://docs.astral.sh/uv/getting-started/installation/) installed,
run `uv tool install .` once. If uv asks you to update your path, run
`uv tool update-shell` and reopen the terminal. With an active Python 3.11+
virtual environment, `python -m pip install .` also works.

You can skip that step by replacing `pypoe` in each command with
`uv run --locked --no-dev pypoe`. The launchers use this form.
Run commands from the same folder to reuse downloads and find your drafts.

## Search and save

Try the included unique items without a game install or wiki login.

```sh
pypoe data uniques hail
pypoe export unique Widowhail -o Widowhail.wiki
```

Unique names and drafts come from the included PoE2DB snapshot. Downloading
a new game build does not update it. Skill levels in the draft reflect the
source popup, not necessarily every copy of the item. For a newer snapshot,
[refresh the index or selected names](../../CONTRIBUTING.md#refresh-poe-2-uniques) and use
the same file for both commands. Reviewed aliases resolve to the current
name and never create duplicate drafts in `--all`. See the
[1.0 launch review](poe2-uniques-1.0.md) for aliases, variants and unresolved names.

```sh
pypoe data uniques agnar --snapshot candidate.json
pypoe export unique Agnar --snapshot candidate.json
```

For other items and gems, get the default PoE 2 build once. The files go
into `.cache/pypoe2/1.0.0.2.8`. If interrupted, restart `pypoe start`
or repeat the download command. Both reuse verified files.
PyPoE checks completed files and continues with any missing ones.

```sh
pypoe data download 1.0.0.2.8
pypoe data items bow
pypoe export item "Crude Bow" -o "Crude Bow.wiki"
pypoe data gems ice
pypoe gem export "Ice Nova" --text "Ice Nova.wiki"
```

- Search by part of a name, or omit the search text for the full list.
  Try `pypoe data items two stone`. Searching for `ringmail` also finds
  `Ring Mail` alongside `Ornate Ringmail`. Use the displayed spelling for
  export. If a name has several versions, copy the full label, including
  parentheses. For example, run
  `pypoe export item "Two-Stone Ring (Fire and Cold)"` or
  `pypoe gem export "Spark (Skill Gem)"`. The label helps you choose the
  right item. The draft keeps its in-game name.
- Omit the output option to print the text. A direct file export can replace
  an existing file. The guided exporter always suggests an unused name.
- To save gem text **and artwork**, use `pypoe gem export "Ice Nova" -o ice-nova`.
  Choose a new folder. Missing artwork may download from the game servers.
- To save separate drafts, quote each name and use
  `pypoe export item "Crude Bow" "Shortbow" --split -o bows`.
  For exact names or repeated `--id` options, an unmatched entry stops the
  export before it replaces your drafts. The same applies if a required
  item component's bundle is missing, even with `--quiet`.
- A class name includes every matching class ID. On PoE 2 1.0,
  `pypoe export item --class "Map Fragments"` groups both
  `MapFragment` and `AtlasCurrency`. Use `--class-id AtlasCurrency` to narrow it to one ID.
- To save modifiers for one group, use `pypoe export mod --domain tablet -o tablets.wiki`.
  You can also use names with spaces, like `--domain "Vault Key"`, or narrow the
  list with `--generation-type prefix` or `--generation-type suffix`.
- A Lua export that produces multiple modules needs a separate file for each.
  For example, use `pypoe export lua keywords --split -o keywords` to save
  the keyword rows and their lookup table. A single module such as
  `pypoe export lua tags -o tags.lua` can still go directly to a file or stdout.
- For a local batch, use `pypoe export all -o pages` with an empty folder.
  This writes thousands of files. Omit `-o pages` to render and print a summary.
  Add `--wiki-titles titles.json` with a JSON list of existing titles, such as
  `["Aegis Aurora", "Module:Game/gem_tags"]`, to count new and existing
  pages. Spaces and underscores match. **Update** means the title exists,
  not that the page text changed.

## Read tables

```sh
pypoe data tables Item
pypoe export table ItemClasses --objects -o items.json
pypoe export table BaseItemTypes ItemClasses -o tables.json
pypoe export table --all --compact -o all-tables.json
```

`data tables` searches the built-in layouts offline. A specific game build
can omit some of those tables. Use `--objects` for a field name on every
value, or omit it for smaller rows with a separate header. Add `--compact`
to remove indentation and line breaks without changing values.

`--all` skips schema tables absent from the selected data. If the index
lists a table but its bundle is missing, the export stops rather than
writing a partial result. Without an index, PyPoE cannot tell whether
your loose files are complete.

After a `--table` download, export the downloaded tables by name instead.
To check a full cache offline, run `pypoe data download BUILD --check`
with the same build, game and cache parent. If incomplete, the check
prints a repair command. Run it without `--check` only when you want to
download missing data.

Use `--language French` to override the saved language for one export.
The language names in `pypoe settings set --help` are case-insensitive.
For loose files, an exact translation folder name also works. If no
localized file exists, PyPoE uses the base table. To require a particular
file, use its exact client path.

Each table has one output name. An exact client path takes precedence over
a bare table name. To compare two versions of the same table, export each
path separately. For example, if both languages are cached:

```sh
pypoe export table Data/Balance/ItemClasses.datc64 --patch 1.0.0.2.8 -o english.json
pypoe export table Data/Balance/French/ItemClasses.datc64 --patch 1.0.0.2.8 -o french.json
```

For Parquet, use separate output directories instead.

When a terminal or pipe uses a legacy encoding, JSON on stdout escapes
non-ASCII characters so names survive a round trip. Saved JSON files
still use UTF-8. To force the escapes for a table, add `--ascii`.

JSON cannot represent NaN or infinity. If a number is non-finite, PyPoE
reports the table, zero-based row and column name. Use Parquet to preserve
these values. When writing to stdout, PyPoE buffers multi-table exports
and tables with floating-point columns so a late error cannot leave partial
JSON in a pipe. Large buffers use temporary disk space.

Parquet needs PyArrow in the same environment as `pypoe`. From the project
folder, choose the method you used to install PyPoE:

- **uv tool:** `uv tool install --force ".[parquet]"`. Running `uv sync` only
  changes the project environment, not the installed tool.
- **pip:** `python -m pip install ".[parquet]"` in the active virtual environment.

Then run `pypoe export table ItemClasses --format parquet -o tables`. To run
from the checkout instead, use:

```sh
uv run --locked --no-dev --extra parquet pypoe export table ItemClasses --format parquet -o tables
```

PyPoE writes all selected tables to temporary storage before replacing any
existing files, so leave room for both copies. In an existing directory,
the final replacements happen one file at a time.

## Choose a build

PyPoE chooses the table layout from the game and build. If you have an older
command, remove `--schema`. The old `version` setting is ignored. For a PoE 2
build such as 0.5.5.10, use `--patch 0.5.5.10`.

- **PoE 2** · `pypoe gem` shows the current default. `pypoe data download`
  without a number looks up the live build. A newer layout may need a PyPoE
  update. Repeat the exact build with `--patch` when searching and exporting.
- **Your own files** · Use `pypoe start --data-dir "My game folder"` or
  add `--data-dir` to the relevant search and export commands. Select the folder
  containing `Bundles2`. Give `--patch` for an unversioned folder. Gem exports
  require its index. For loose files and older layouts see `pypoe help export table`.
- **PoE 1** · Use `--game 1`. Without a saved folder or download, PyPoE looks
  for a local Steam installation or a registered Windows client. To choose
  a specific build, run
  `pypoe data download 3.30.0.9 --game 1` and then
  `pypoe export table ItemClasses --game 1 --patch 3.30.0.9 -o classes.json`.
  If the cache has a `manifest.json`, it must be valid and match `--patch`.
  Older caches without a manifest still work, but verify their build yourself.

## When something goes wrong

| What happened | What to try |
| --- | --- |
| My computer cannot find `pypoe` | Open a terminal in the extracted folder and use `uv run --locked --no-dev pypoe start`. |
| No matching item | Search `data uniques`, `data items` or `data gems`. A base item and a unique have different names. |
| Missing file or incomplete download | Run `pypoe data download 1.0.0.2.8 --check` offline. Repeat the download without `--check` to repair the default build. |
| Wrong language or game folder | Check `pypoe settings`. To restore English, run `pypoe settings unset language`. For a separate profile, add `--config FILE` to both commands. |
| I need to report a problem | Repeat with `--debug`. Include the command, game and build. Remove personal paths and credentials before sharing. |

Run `pypoe --help` for every command, or `pypoe help gem export` for
one task. `-q` hides progress. `python -m PyPoE` works in an environment
where the package is installed. For tab completion in Bash, run
`source <(pypoe --completion bash)`. Substitute `zsh`, `fish` or `powershell`
in `pypoe --completion bash` to print a script for that shell.
