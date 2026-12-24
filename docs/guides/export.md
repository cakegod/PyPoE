# Export from the command line

For a numbered menu, [open the guide](../../README.md#make-your-first-draft).
These examples use the shipped Python CLI. The [native app](../plans/goose.md#current-engine-boundary) does not support every command shown in help.

## Set up the command

Open a terminal in the folder containing `pyproject.toml`. With
[uv](https://docs.astral.sh/uv/getting-started/installation/) installed,
run `uv tool install .` once. If uv asks you to update your path, run
`uv tool update-shell` and reopen the terminal. With an active Python 3.15 (3.15.3 or later patch)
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
group is split into [wiki review and site actions](release.md). Regenerate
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

**Home.** Choose **Browse**, **Export**, **Wiki**, **Game data** or **Settings**.
Use **↑↓** to move and **Enter** to open. Start typing anywhere on Home.
Try `Widowhail` to find an item, `draft passive` to prepare local drafts,
or `language` to open the language picker. Search for `icons` to jump to
the icon preference, then press **Enter** to change it.

Read the shortcut beside the selected row. **Enter Configure** on a Wiki topic
opens its settings; it does not start the comparison or export. When the label
already names a command, such as **Save changes**, only **Enter** appears beside it.

If a task and a resource share a name, choose **All resources** at the
end of the list. Without a local PoE 2 build this searches bundled uniques
and table schemas. Resize to at least 102 columns by 30 rows to interact.
**Esc** clears a filter or goes back, **F1** shows help and **Ctrl+Q** quits.
Open **Settings → CLI reference** or type `cli reference` on Home to read command help without running anything.

If you saved a Wiki account in the OS keyring, the TUI signs in automatically
at startup unless you use `--offline`. Comparisons and downloads [reuse the
signed-in session](release.md#wiki-sessions-in-the-tui) until you sign out,
change accounts or close the TUI. Browsing, typing and highlighting do not
approve a live comparison, download or edit. Each of these has its own
confirmation with **Cancel** selected. Check the destination
and effect, then press **↓** and **Enter** to proceed. **PgUp/PgDn** scroll
long details without changing the choice. **Esc** cancels.

**Search and preview.** Type a name to preview the first match. Press **↓**
to browse the results and **/** to edit the search. **Enter** replaces the
results with the selected resource’s actions, keeping the preview in place.
Type to filter those actions, or select one with **↑↓** and **Enter**.
**Tab** moves to a scrollable preview. **Esc** clears a filter or returns to
the same search and selection. Choose **Technical details** for paths and
diagnostics.

- Unique items use the included PoE 2 unique item database. Gems and base items use local PoE 2
  files. Paste an exact `Metadata/…` ID to select by ID. **View gem JSON** opens the gem source (up to 4 MiB;
  **←→** changes pages). Gem details require a known build and a local index.
- **Illustrated cards.** On Sixel or Kitty graphics terminals, active gems use
  the selected build's draft with a top-left skill icon, right-hand cover,
  named sections and Fontin typography. PyPoE looks up artwork by game asset
  identifiers on PoE2DB's CDN and fonts, headers and separators on PoE2Wiki.
  Gems without cover artwork show only their header icon. Drafts are
  rendered locally, not uploaded. Other resources can display a published
  MediaWiki card by title; its contents may differ from the selected build.
  Cached and missing cards load automatically. You can still choose **Load online
  card…** from Actions; manual loading asks before fetching. Opening a website
  requires separate approval.
  Multiple-variant
  drafts without a single title and unavailable cards stay in text mode.
- The image renderer needs Chrome or Chromium. To install Playwright's browser
  explicitly, run `uv run --locked --extra tui playwright install chromium`.
  Without graphics support or in **`pypoe --offline tui`**, the TUI displays
  the local text card. Offline mode disables all wiki and CDN requests.
- Gem previews reuse a read-only game reader and a sandboxed renderer. The
  disposable preview cache (`$XDG_CACHE_HOME/pypoe/tui.sqlite3`, normally
  `~/.cache/pypoe/tui.sqlite3`) keeps up to 128 MiB of data. Cards expire
  after one day, assets and fingerprinted drafts after seven. Close the TUI
  and remove that file to force a fresh preview. Exports never use it.
- Tables search bundled schema names, not a list of installed tables.
  **←→** changes rows while the list or preview has focus. **Ctrl+←→** jumps to the first or last
  preview row. Large tables show the sample size and the total row count.
  Use **Retry preview** after restoring missing data, without losing the
  filter or selection. The second launch example opens Tables directly with
  an explicit directory, game and language instead of discovering a source.

**Game data.** PyPoE uses `PYPOE2_DATA_DIR`, a saved terminal folder,
or the CLI's configured folder and local cache discovery. If the default
build isn't present, other versioned caches can be used. PyPoE reads the
build from the manifest or versioned folder, not the latest remote version.
For loose files with an unknown build, choose **Identify unknown build**
only if you know the version. Selecting a build is not verification.
Choose a cached build to switch immediately, or **Verify active build**
to check its required files against the local manifest. You can also check
specific tables. **Esc** cancels a check. Neither check repairs files.

For PoE 2, use **Game data** in the [native browser](../../README.md#browse-without-python-linux).
For PoE 1, **Check latest build online…** asks before contacting the version service. You can also enter a specific version. Review the build and
cache destination, then select **Download build** to fetch missing or damaged files.
`pypoe --offline tui` disables both network actions. No wiki changes are made.

**Operation feedback.** Watch the activity line for the current phase and
elapsed time. File and page counts refer to the current phase. A download's
byte count, speed and ETA refer to the **current file**, not the whole build.
A percentage appears only when the total is known. “No update” reports the
age of the last progress message; it does not mean the operation failed.
Read-only checks can be cancelled with **Esc**. Wait for writes to finish.

**Settings.** Choose **Language** or **High contrast**, then **Save changes**.
**Esc** restores the previous display and language. This does
not save a game folder, build or search history. **Wiki account** manages the
active identity. Press **F2** from any main screen to open Settings.

**Icons.** The default uses Nerd Fonts v3 Material Design icons. Select a regular
Nerd Font in your terminal (the Mono variant shrinks icons). For an unpatched
font, switch **Settings → Icons** to **Unicode**. Choose **Minimal** to hide
resource and navigation badges while keeping marks, warnings and action symbols.
Press **Enter** to cycle between styles, then choose **Save changes**.
All styles keep the same text columns. Text labels and the focus bar remain
visible without color. **High contrast** switches to a higher contrast theme.

Use the [native browser](../../README.md#browse-without-python-linux) to view
and save individual drafts. For tables, **Save as…** exports all rows, even
when the preview shows a sample. Enter a new `.json` file name and press **Enter** to review.
Select **Create file** to create the file and missing folders without overwriting
existing files. PyPoE exports again, so changes since preview are included.
If the header or a
single formatted row exceeds 64 KiB, use the command under **Technical details**. Neither **Esc** nor **Ctrl+Q** interrupts a
confirmed save or download. For scripts and pipes use the CLI directly.

### Export a whole topic

Choose a local build in **Game data** or use the bundled unique item snapshot. Open **Export**
and choose a topic. Type `draft passive` or `export packs` on Home or in
Wiki to go straight to an export. Check the build and
language. **Details** shows full paths. Select **Format** and press **Enter**
to switch formats where available.

| PoE 2 topic | Files | CLI comparison topic |
| --- | --- | --- |
| Gems | Wikitext and gem audit | `gem` |
| Base items | Wikitext or Lua | `item` |
| Modifiers | Wikitext or Lua | `mod` |
| Passive skills | Wikitext or Lua | `passive` |
| Areas | Wikitext or Lua | `area` |
| Ascendancies | Wikitext or Lua | `ascendancy` |
| Unique items | Wikitext or Lua from the bundled snapshot | `unique` |
| Skills, monsters | Wikitext or Lua | Local only |
| Lua modules | One or more Lua drafts per named exporter | `module` |
| Game tables | Lua catalog, data pages and `tables.json` | `data` |

The PoE 1 menu also offers masteries, Incursion rooms and map items. Select a
named module to see the Lua exporters available for that game. The terminal
uses your saved language for commands without a language option.

Accept the suggested new folder or select **New folder** to change it, then select **Save drafts**.
The browser shows where it saved the files and any errors. For gems and
game tables, press **Enter** on the result screen to page through the full
report, including a partial export. This works offline without a wiki preview.

To [compare against the wiki](release.md#review-a-release), choose **Wiki → Compare pages**, then a topic.
The form describes how the topic is matched. Only a new live comparison of gems
or base items offers **Article matching** (Smart or Exhaustive). A **Wiki XML
dump** can help seed these live reads. Other topics use page titles or the game
table catalog, not the item index. **Include new pages** is on by default where
available. Choose **Reports folder** to change where the results go. Choose
**Wiki → Offline copies** for local comparisons, or **Wiki → Review history** to
reopen a saved review.

- **Esc Stop** interrupts a comparison, draft export, wiki download or copy
  import. Wait for the controls to return before restarting. Completed wiki
  cache batches are kept. Interrupted reports and draft folders may be partial.
  This shortcut does not interrupt a confirmed publication.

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
into `.cache/pypoe2/1.0.0.5.2`. If interrupted, restart `pypoe start`
or repeat the download command. Both reuse verified files.
PyPoE checks completed files and continues with any missing ones.

```sh
pypoe build download --patch 1.0.0.5.2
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
- To save **all gem drafts** without a wiki connection, run
  `pypoe gem export --all --output-dir gems`. Choose a new folder. Each
  public variant gets its own numbered file. Check drafts marked `review`
  against `gems.json`. If a variant fails, the command reports an error and
  leaves that gem's variants out. Other drafts are still available.
- To save gem text **and artwork**, use `pypoe gem package "Ice Nova" --output-dir ice-nova`.
  Choose a new folder. Add `--allow-download` only if you want to fetch
  missing artwork from the matching game build.
- To save separate drafts, quote each name and use
  `pypoe item export "Crude Bow" "Shortbow" --output-dir bows`.
  For exact names or repeated `--id` options, an unmatched entry stops the
  export before it saves any drafts. The same applies if a required
  item component's bundle is missing, even with `--quiet`.
- To save **all base items**, use `pypoe item export --all --output-dir items`.
  Check files marked `review` for missing client data or translations. The
  summary lists records that could not be exported. A name such as
  `Two-Stone Ring (Fire and Cold)` distinguishes drafts. A wiki comparison
  needs a matching metadata ID to update that variant.
  Add `--format lua` for one Lua table per item.
- A class name includes every matching class ID. On PoE 2 1.0,
  `pypoe item export --class "Map Fragments"` groups both
  `MapFragment` and `AtlasCurrency`. Use `--class-id AtlasCurrency` to narrow it to one ID.
- Try one modifier with `pypoe mod export --id Strength1`. To save all of
  them, use `pypoe mod export --all --output-dir modifiers`. Add `--format lua`
  for Lua or `--language English` to select the PoE 2 translation. Check drafts
  marked `review` before use. Run with `--debug` to see every reason.
- To save modifiers for one group, use `pypoe mod export --domain tablet -o tablets.wiki`.
  You can also use names with spaces, like `--domain "Vault Key"`, or narrow the
  list with `--generation-type prefix` or `--generation-type suffix`.
- On PoE 2, `pypoe passive export --all --output-dir passives` saves regular
  and alternate skills together. To limit an export to alternate skills, use
  `--alternate`, as in `pypoe passive export --alternate --id kalguur_keystone_1`.
- Areas with the same name can have different connections and bosses.
  Use `pypoe area export --id G2_3` for one version of The Halani Gates or
  `pypoe area export --all --output-dir areas` for every supported area.
- For one ascendancy, run `pypoe ascendancy export Deadeye`. To save
  them all, use `pypoe ascendancy export --all --output-dir classes`.
  The filenames use the client ID, such as `ascendancy_Ranger1.txt`.
- A Lua export that produces multiple modules needs a separate file for each.
  For example, use `pypoe module export keywords --output-dir keywords` to save
  the keyword rows and their lookup table. A single module such as
  `pypoe module export tags -o tags.lua` can still go directly to a file or stdout.
  PoE 2 monster resistances retain the client's numbered lists, such as
  `cold1` through `cold5`. Map multipliers use the level shared by the map
  and boss tables. For packs, check skipped members and count mismatches in
  the module preview's `todos.jsonl` before using the drafts.
- For the English PoE 2 game table catalog, use
  `pypoe table catalog --offline --patch BUILD --data-dir CLIENT_DIR --output-dir catalog`.
  The new directory contains `catalog.lua`, its hashed Lua shards under `data/`,
  and `tables.json`. A partial export saves the readable tables and returns exit
  code 1. In `tables.json`, check `error` and `unknown` for unreadable tables
  and `absent` for schema tables missing from this client. For a readable table,
  `unindexed` maps duplicate keys to zero-based row numbers. The empty key
  lists rows without an ID. Use `row=` with the same build to inspect those rows.
  `rowsForKey(tableName, id)` in Lua (or `view=rows` in wikitext) returns all
  matching row numbers. Use `id=''` in Lua for the blank group. Singular
  lookups still refuse ambiguous keys. `layout=empty` proves only that the file
  contains an exact zero-row DAT, not that a future layout is understood.
  `layout=languages` uses inline strings rather than ordinary DAT offsets.
  `layout=mat_table` is a binary index, not a conventional DAT. Read by row
  number: section 1 stores `Key` and `Unknown0`, section 2 stores `Key`, the
  zero-based `Offset` and the corresponding `Words` (unsigned 16-bit values).
  Keys are ordered within each section. These are structural labels only;
  the client does not supply their gameplay meaning.

  Publication requires one outcome per discovered table and verifies every
  local shard against the table directories and its SHA-256. An unreadable
  or unknown table blocks publication unless a verified previous copy can
  be retained under its original build. Missing tables stay distinct from
  confirmed empty tables. For 1.0.0.4.3 and 1.0.0.5.2 the index, ordered physical schema,
  table and row counts, absent tables, shard count and ambiguous or blank
  lookup totals must also match the [reviewed build](../plans/redesign.md#ordered-schemas-and-release-checks).
- Under **Export** on Home, choose **Lua modules** or **Game tables** from
  your PoE 2 source. With PoE 1 selected, you can export base items, modifiers,
  and that game's named modules. PoE 1 exports use the CLI profile's language.
  The PoE 1 base item action passes `--exclude-gems`.
- For a local batch, use `pypoe batch export --output-dir pages` with an empty folder.
  This writes thousands of files. Omit `--output-dir pages` to render and print a summary.
  Add `--game 1` for all 25 PoE 1 exporters, including gems, alternate passives,
  maps and the 13 Lua groups. The default PoE 2 batch keeps gems separate.
  Use `pypoe gem export --all --output-dir gems` for their drafts and audit.
  A second title in a local export is an alternative destination. Publishing
  requires a single verified target.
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
pypoe build verify --offline --game 2 --patch 1.0.0.5.2 --cache-dir .cache/pypoe2 --table ItemClasses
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
pypoe table export Data/Balance/ItemClasses.datc64 --patch 1.0.0.5.2 -o english.json
pypoe table export Data/Balance/French/ItemClasses.datc64 --patch 1.0.0.5.2 -o french.json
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
pypoe gem inspect "Ice Nova" --data-dir "My game folder" --language English --patch 1.0.0.5.2
pypoe gem export "Ice Nova" --data-dir "My game folder" --language English --patch 1.0.0.5.2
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
| Missing file or incomplete download | Run `pypoe build verify --patch 1.0.0.5.2` offline. Run the suggested `build download` command to repair the default build. |
| Wrong language or game folder | Check `pypoe config show`. To restore English, run `pypoe config unset language`. For a separate profile, add `--config FILE` to both commands. |
| I need to report a problem | Repeat with `--debug`. Include the command, game and build. Remove personal paths and credentials before sharing. |

Run `pypoe --help` for every command, or `pypoe help gem export` for
one task. `-q` hides progress. `python -m pypoe` works in an environment
where the package is installed. For tab completion in Bash, run
`source <(pypoe --completion bash)`. Substitute `zsh`, `fish` or `powershell`
in `pypoe --completion bash` to print a script for that shell.
