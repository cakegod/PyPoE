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

## Command conventions

Use **resource then action**: `pypoe unique find`, `pypoe unique export`.
Quote each full name or search phrase as one argument. To pass a name
starting with a dash, put it last after `--`. A successful search with no
matches prints nothing; an exact export fails if any name is missing.
Use `--offline` to reject network operations, including optional downloads.

Use `-o FILE` or `--output FILE` for one document. Omit it or use `-o -` for
stdout. Use `--output-dir DIR` for multiple files and `--images-dir DIR` for
separate artwork. Use fresh destinations. Progress and errors go to stderr.
Repeat a filter like `--id` or `--class` for multiple values, not a scalar
like `--game`. Exit status 2 means invalid syntax; 1 means the task failed.

**Upgrading scripts:** the old command groups are not aliases. Replace
`data uniques`, `data items`, `data tables` and `data gems` with the singular
resource and `find`. Reverse `export RESOURCE`; use `module export` for Lua
modules and `batch export` for the whole suite. Replace `--split -o DIR` with
`--output-dir DIR`. Use `config show` instead of `settings`. The old `update`
group is split into [wiki, site and release actions](release.md). Regenerate
shell completion scripts after upgrading.

Two old gem commands still parse **but produce different output**:

- `gem export NAME -o DIR` used to create an artwork folder. Now `-o` writes
  one text file, even if the name looks like a folder. For text and art use
  `pypoe gem package NAME --output-dir DIR`. Add `--allow-download` only if
  missing artwork may be downloaded.
- `gem check -o audit.json` and `gem check -o -` used to select JSON. The
  default is now a readable summary, regardless of destination. Use
  `pypoe gem check --format json -o audit.json` or `--format json -o -`.

To generate a schema, pass a local JSON file to `pypoe schema generate schema.json`
or explicitly request an HTTP(S) URL or `--upstream`. Only `build download` gets
game data; gem packages can fetch missing artwork with `--allow-download`.
The guide always asks before starting a game download.

## Terminal browser

The optional browser needs an interactive terminal. From the checkout, run
`uv run --locked --no-dev --extra tui pypoe tui`. To install the extra instead,
use `uv tool install --force ".[tui]"` or `python -m pip install ".[tui]"`
in your virtual environment. The ordinary commands and the numbered `start`
guide do not require Textual.

```sh
pypoe tui
pypoe tui table --game 1 --data-dir tests/fixtures/minimal_data --language English
```

- **Uniques:** `pypoe tui` opens the bundled PoE 2 snapshot. Type part
  of a name and press **Enter**, or just press **Enter** to list all names.
  Use **↑↓** and **Enter** to preview a wiki draft.
- **Tables:** the second example uses a small fixture from the checkout.
  For your own data, replace the path with the folder containing `Data`
  or `Bundles2`. The directory is required. Defaults are **game 2** and
  **English**; no saved profile or installation is selected automatically.
  Search shows bundled schema names, not a list of installed tables.
  Choose one to preview it. **←→** changes rows; **Ctrl+←→** jumps to
  the first or last row. **F3** shows the resolved directory and requested
  language. Missing translations may fall back to English.
- **Save new:** from a draft or a complete, nonempty table preview, press
  **Ctrl+S** and enter a new local path (`.json` for tables). **Enter**
  reviews the destination. Press **Ctrl+S** again to create the file.
  PyPoE creates missing folders and never overwrites an existing file.
  It exports again from the current source, so changes since preview are
  included. For tables this saves **all rows of one table** as compact JSON,
  not just the selected row. If the compact JSON or any formatted row
  exceeds 64 KiB, use the displayed command instead.
- **F4 All tasks:** filter by name or command, then use **Enter** and **↑↓**
  to choose a task and a mode. **Open** focuses this session's search or
  preview, or opens a form. Nothing runs automatically. **Help** shows the
  CLI help command for other modes. From a unique session, use
  `pypoe tui table --help` to see how to start a separate local table session.
- **Local PoE 2 searches:** filter **F4** for `item find` or `gem find`.
  Choose a local game folder and language. The optional schema field takes
  a patch number. It selects a layout but does not verify the installed build.
  Press **F5** to review and **Enter** to run. **F2** shows the source,
  command and any warnings. Missing translations may fall back to English.
  Results show nonbreaking spaces as escapes. Selecting a name preserves it
  exactly, including those spaces.
- **Gem source:** press **Enter** on a gem result or open `gem inspect`
  from **F4**. Choose **Name** or **Metadata ID**, review with **F5**,
  then press **Enter** for a JSON preview. This needs a known patch and
  local index. The reported digests do not verify the whole build. Use the
  CLI to compare a local article or save a report.
- **Verify a build:** in either session, filter **F4** for `build verify`.
  Enter the game, exact patch and parent folder containing your build folders.
  Use **←→** and **Space** to select **Tables only** (one per line) or
  **Whole build** (required files). **F5** reviews the check; **Enter** runs
  it. **Esc** cancels a running check. This compares local files to the local
  manifest, not an independent source. It never downloads or repairs anything.
- **In either view:** **Esc** cancels a search or goes back. **F2** opens
  diagnostics when available. **End** in a preview shows commands to print
  the result in a POSIX shell. Use the installed example with the matching
  PyPoE on your path, or the `uv` example from the checkout. **Ctrl+Q** quits.
  Neither **Esc** nor **Ctrl+Q** interrupts a save in progress.

For pipes and scripts use the corresponding CLI commands directly.
Neither browser contacts the wiki or CDN.

## Search and save

Try the included unique items without a game install or wiki login.

```sh
pypoe unique find hail
pypoe unique export Widowhail -o Widowhail.wiki
```

Unique names and drafts come from the included PoE2DB snapshot. Downloading
a new game build does not update it. Skill levels in the draft reflect the
source popup, not necessarily every copy of the item. For a newer snapshot,
[refresh the index or selected names](../../CONTRIBUTING.md#refresh-poe-2-uniques) and use
the same file for both commands. Reviewed aliases resolve to the current
name and never create duplicate drafts in `--all`. See the
[1.0 launch review](poe2-uniques-1.0.md) for aliases, variants and unresolved names.

```sh
pypoe unique find agnar --unique-snapshot candidate.json
pypoe unique export Agnar --unique-snapshot candidate.json
```

For other items and gems, get the default PoE 2 build once. The files go
into `.cache/pypoe2/1.0.0.2.8`. If interrupted, restart `pypoe start`
or repeat the download command. Both reuse verified files.
PyPoE checks completed files and continues with any missing ones.

```sh
pypoe build download --patch 1.0.0.2.8
pypoe item find bow
pypoe item export "Crude Bow" -o "Crude Bow.wiki"
pypoe gem find ice
pypoe gem export "Ice Nova" -o "Ice Nova.wiki"
```

- Search by part of a name, or omit the search text for the full list.
  Try `pypoe item find "two stone"`. Searching for `ringmail` also finds
  `Ring Mail` alongside `Ornate Ringmail`. Use the displayed spelling for
  export. If a name has several versions, copy the full label, including
  parentheses. For example, run
  `pypoe item export "Two-Stone Ring (Fire and Cold)"` or
  `pypoe gem export "Spark (Skill Gem)"`. The label helps you choose the
  right item. The draft keeps its in-game name.
- Omit the output option to print the text. A file export refuses to replace
  existing files. The guided exporter suggests an unused name.
- To save gem text **and artwork**, use `pypoe gem package "Ice Nova" --output-dir ice-nova`.
  Choose a new folder. Add `--allow-download` only if you want to fetch
  missing artwork from the matching game build.
- To save separate drafts, quote each name and use
  `pypoe item export "Crude Bow" "Shortbow" --output-dir bows`.
  For exact names or repeated `--id` options, an unmatched entry stops the
  export before it saves any drafts. The same applies if a required
  item component's bundle is missing, even with `--quiet`.
- A class name includes every matching class ID. On PoE 2 1.0,
  `pypoe item export --class "Map Fragments"` groups both
  `MapFragment` and `AtlasCurrency`. Use `--class-id AtlasCurrency` to narrow it to one ID.
- To save modifiers for one group, use `pypoe mod export --domain tablet -o tablets.wiki`.
  You can also use names with spaces, like `--domain "Vault Key"`, or narrow the
  list with `--generation-type prefix` or `--generation-type suffix`.
- A Lua export that produces multiple modules needs a separate file for each.
  For example, use `pypoe module export keywords --output-dir keywords` to save
  the keyword rows and their lookup table. A single module such as
  `pypoe module export tags -o tags.lua` can still go directly to a file or stdout.
- For a local batch, use `pypoe batch export --output-dir pages` with an empty folder.
  This writes thousands of files. Omit `--output-dir pages` to render and print a summary.
  Add `--wiki-titles titles.json` with a JSON list of existing titles, such as
  `["Aegis Aurora", "Module:Game/gem_tags"]`, to count new and existing
  pages. Spaces and underscores match. **Update** means the title exists,
  not that the page text changed.

## Read tables

```sh
pypoe table find Item
pypoe table export ItemClasses --objects -o items.json
pypoe table export BaseItemTypes ItemClasses -o tables.json
pypoe table export --all --compact -o all-tables.json
```

`table find` searches the built-in layouts offline. A specific game build
can omit some of those tables. Use `--objects` for a field name on every
value, or omit it for smaller rows with a separate header. Add `--compact`
to remove indentation and line breaks without changing values.

`--all` skips schema tables absent from the selected data. If the index
lists a table but its bundle is missing, the export stops rather than
writing a partial result. Without an index, PyPoE cannot tell whether
your loose files are complete.

After a `--table` download, export the downloaded tables by name. To check
the selected bundles and index **without downloading or changing files**:

```sh
pypoe build verify --offline --game 2 --patch 1.0.0.2.8 --cache-dir .cache/pypoe2 --table ItemClasses
```

`--cache-dir` is the parent of the build folder, not the numbered folder
itself. Repeat `--table` to check more tables. A successful named check
reports `selected tables verified`, even if other files are missing.
Omit all `--table` filters to check the full build and get a `cache complete`
summary. If incomplete, the check prints a separate `build download` repair
command. Run it only when you want to download missing data.

Use `--language French` to override the saved language for one export.
The language names in `pypoe config set --help` are case-insensitive.
For loose files, an exact translation folder name also works. If no
localized file exists, PyPoE uses the base table. To require a particular
file, use its exact client path. A new `.json` next to a table is fine.
Do not use a game metadata path or a possible input name for the selected
table as your destination, even if the localized file doesn't exist yet.

Each table has one output name. An exact client path takes precedence over
a bare table name. To compare two versions of the same table, export each
path separately. For example, if both languages are cached:

```sh
pypoe table export Data/Balance/ItemClasses.datc64 --patch 1.0.0.2.8 -o english.json
pypoe table export Data/Balance/French/ItemClasses.datc64 --patch 1.0.0.2.8 -o french.json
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

Then run `pypoe table export ItemClasses --format parquet --output-dir tables`. To run
from the checkout instead, use:

```sh
uv run --locked --no-dev --extra parquet pypoe table export ItemClasses --format parquet --output-dir tables
```

Choose a new output directory. PyPoE stages every selected table before
publishing the directory. A missing or malformed table leaves no partial set.

## Choose a build

For PoE 2 `item find`, `item export`, `gem find`, `gem inspect` and `gem export`,
give both the folder and the language to skip your default profile:

```sh
pypoe item find bow --data-dir "My game folder" --language English
pypoe item export "Crude Bow" --game 2 --data-dir "My game folder" --language English
pypoe gem find glace --data-dir "My game folder" --language French
pypoe gem inspect "Ice Nova" --data-dir "My game folder" --language English --patch 1.0.0.2.8
pypoe gem export "Ice Nova" --data-dir "My game folder" --language English --patch 1.0.0.2.8
```

This override does not change saved preferences. An explicit `--config FILE`
is still read. If a translation is missing, a table can fall back to English.
Use the build matching your files for gem inspection and export. With an
explicit `--data-dir`, `gem export` does not use or update the draft cache.
For PoE 1 item exports, select the language with `--config FILE` instead.

PyPoE chooses the table layout from the game and build. If you have an older
command, remove `--schema`. The old `version` setting is ignored. For a PoE 2
build such as 0.5.5.10, use `--patch 0.5.5.10`.

- **PoE 2** · `pypoe gem` shows the current default. `pypoe build download`
  and `pypoe build verify` use the same pinned build. Only
  `build download --latest` looks up the live build, and it fails rather than falling back.
  Repeat the exact build with `--patch` when searching and exporting.
- **Your own files** · Use `pypoe start --data-dir "My game folder"` or
  add `--data-dir` to the relevant search and export commands. Select the folder
  containing `Bundles2`. `gem find` can search an unversioned folder; to export,
  package, inspect or check those gems, supply the matching `--patch BUILD` as
  well. These commands need the index to pin the source. For loose files
  and older layouts see `pypoe help table export`.
- **PoE 1** · Use `--game 1`. Without a saved folder or download, PyPoE looks
  for a local Steam installation or a registered Windows client. To choose
  a specific build, run
  `pypoe build download --patch 3.30.0.9 --game 1` and then
  `pypoe table export ItemClasses --game 1 --patch 3.30.0.9 -o classes.json`.
  If the cache has a `manifest.json`, it must be valid and match `--patch`.
  Older caches without a manifest still work, but verify their build yourself.

## When something goes wrong

| What happened | What to try |
| --- | --- |
| My computer cannot find `pypoe` | Open a terminal in the extracted folder and use `uv run --locked --no-dev pypoe start`. |
| No matching item | Search `unique find`, `item find` or `gem find`. A base item and a unique have different names. |
| Missing file or incomplete download | Run `pypoe build verify --patch 1.0.0.2.8` offline. Run the suggested `build download` command to repair the default build. |
| Wrong language or game folder | Check `pypoe config show`. To restore English, run `pypoe config unset language`. For a separate profile, add `--config FILE` to both commands. |
| I need to report a problem | Repeat with `--debug`. Include the command, game and build. Remove personal paths and credentials before sharing. |

Run `pypoe --help` for every command, or `pypoe help gem export` for
one task. `-q` hides progress. `python -m PyPoE` works in an environment
where the package is installed. For tab completion in Bash, run
`source <(pypoe --completion bash)`. Substitute `zsh`, `fish` or `powershell`
in `pypoe --completion bash` to print a script for that shell.
