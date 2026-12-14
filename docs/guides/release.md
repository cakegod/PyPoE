# Updating PoE2Wiki

To make a local draft, use [the guide](../../README.md#make-your-first-draft).
For live page comparisons, use the version approved for the patch. Replace
`BUILD` with the exact PoE 2 client build. If PyPoE cannot read a changed
table, resolve the schema mismatch before publishing.

| Goal | Start with | What can write to the wiki |
| --- | --- | --- |
| Review specific base items | `wiki preview --live` | `wiki apply` applies a saved plan |
| Compare a whole topic, including gems | `release preview --live --topic TOPIC` | `release publish` makes a fresh comparison and applies eligible edits |
| Inspect the wiki or its readers | `wiki audit` or `site export` | Neither command publishes |

## Review specific base items

```sh
pypoe wiki preview --live "Crude Bow" --save-plan edits.json
```

This example uses the default build shown by `pypoe gem`. Add `--patch BUILD`
for another build. Download missing game files explicitly with
`pypoe build download --patch BUILD`. Preview reads the live article and
checks your local cache. It needs no login and makes no edit. The article requires
a single `{{Item}}` with a clear metadata ID. Supply more quoted titles for
a batch. Omit `--save-plan` for a diff alone, or choose a new file to save the plan.

Read the proposed changes in the terminal. Lines starting with `-` show the
current text, lines starting with `+` show its replacement, and unmarked
lines give context. `edits.json` is a saved plan for PyPoE. Keep it unchanged.
Repeat `--field NAME` to narrow the mechanical changes and
include related fields together. Check quality text manually, since the
numbers may omit an effect. Use the wiki editor for deletions, ambiguous
articles and changes to prose.

Only after reviewing a plan you created, run `pypoe wiki apply edits.json`.
This checks the original revisions and content before login, applies the
saved edits and verifies each save. If someone edited a page, preview it
again and review the new diff.

## Review a release

Start with a narrow scope. For gems, [check the build and readers](poe2-skill-rendering.md)
before changing articles.

In the [terminal browser](export.md#terminal-browser), use **F3** to choose a
local PoE 2 build. Open **Wiki updates** and choose **Preview** for a
[supported topic](export.md#export-a-whole-topic), such as **Preview gems**.
Check the folder and build shown. Comparisons use English pages.

1. Paste the path to a [saved wiki snapshot](#compare-against-a-saved-wiki),
   or press **F6** to read the live wiki. Offline mode only accepts a file.
2. Choose a reports folder and press **F5**. PyPoE saves a separate folder
   for each comparison. An incomplete snapshot can make pages look missing.
3. Check the totals. Open a problem with **Enter**, or press **F5** to see
   differences, including Lua drafts for manual review. Use **/** to find a title, then **Enter** to select the
   list and **Enter** to open the difference. Use **←** and **→** for more pages.
4. Press **Esc** to return and **F2** for files, including `coverage.jsonl`
   and `gems.json` for gems, `tables.json` for the catalog or individual Lua drafts. Check any
   errors even if the comparison finished.

### Select and publish from the TUI

Gems, base items, modifiers, passives, areas and ascendancies share these
controls. In the preview form, **F7** includes proposed new articles.
**F8** narrows a comparison to a previously saved selection. Both are optional.

1. After a successful comparison, open **F5 Changes**. Use **Enter** to read
   a diff, **Space** to mark a change and **F6** to toggle all matching
   articles across all pages of the filtered list. Problems stay out of the batch.
2. Press **Ctrl+S** to save a new `reviewed.jsonl` in the run folder.
   Offline and snapshot sessions stop here. To resume online, choose the
   same topic and build, **F6 Live**, **F8 Selection** and the saved path.
   Enable **F7** if the selection includes new pages. Compare again.
3. After a live comparison, check the selected titles and the maximum edit
   count. The default is one. **Enter** opens confirmation. **Esc** cancels.
   **F9** submits the confirmed batch to the release CLI. It needs the
   [bot environment settings](#credentials-and-recovery) in the process
   that launched the TUI. The TUI never prompts for a password.
4. Check the number of verified saves and the live pilot before increasing
   the limit. The CLI rechecks the selection fingerprint and every live
   revision. An edited selection requires another review. Reader upgrades
   remain separate from article batches.

For the same live comparison from the command line, run

```sh
pypoe release preview --live --patch BUILD --topic gem --state-dir releases
```

Open the run directory printed at the end. Read `report.json` for completion
and totals, `todos.jsonl` for problems, `coverage.jsonl` for page decisions,
and `plan.jsonl` for before and after text. These files record the comparison.
**Publishing a release compares live revisions again.** To constrain a fresh
comparison to a set of exact article changes, use [a reviewed selection](#publish-a-reviewed-selection).

Each preview gets its own folder under `releases/BUILD/`. To pick the name
in advance, add `--run-id gem-review`. That run's summary will be
`releases/BUILD/gem-review/report.json`, even if the comparison stops early.
Choose a new name for each run. PyPoE refuses to replace an earlier review.
Use `completed`, the command's exit status and the problems in `todos.jsonl`
together. A completed comparison still needs an editor to review it.

When gems share a name, an existing article can still match one distinct
metadata and variant ID. Older articles use metadata and skill ID together.
Check the `game_id` on each held row in `todos.jsonl`. A different variant
needs its own verified target. If the title has no unique match, the whole
group stays in review even with `--create`. Disabled and historical articles
also stay in review.

- Repeat `--topic` to narrow the comparison. A preview defaults to all topics;
  publishing requires at least one topic or explicit `--all`. `--create` includes
  new articles and the first table catalog. Updating an existing catalog can
  also create data modules, which must be verified before activation.
- **Preview Lua modules** shows differences in the review entries and saves
  changed Lua drafts under the run's `modules/` directory for a site maintainer.
  **Preview game tables** uses **F7** to include the first catalog when the
  wiki has none. Saved snapshots can omit the immutable data shards, so use a
  fresh live comparison to verify which shards already exist before publishing.
- Inspect reader changes with `pypoe site export --live --output-dir site`. Review the
  diffs and installation order in `site.json`. Merge local customizations
  manually. `--install-site` on a release includes missing readers and known
  upstream upgrades.
- Only after approval, use `release publish` with the exact `--patch BUILD`,
  the same `--state-dir releases` and `--topic gem`, and `--limit 1` for a pilot.
  The limit includes site edits. Check the saved diff, rendered article and
  affected lists or Cargo rows before increasing it. Saves are verified in
  batches. A blocked topic does not prevent other topics from publishing.

## Publish a reviewed selection

For a pilot or a batch, copy complete lines from a preview's `plan.jsonl` to
`reviewed.jsonl`. Keep one line per approved article. Read each diff first.
The file contains the topic, wiki title, page ID, revision and complete before
and after text. Remove unwanted rows without editing the remaining rows.

Run the same comparison with the selection. For example, to check an existing
gem article before a one-page pilot, run

```sh
pypoe release preview --live --patch BUILD --topic gem --state-dir releases --reviewed reviewed.jsonl
```

Inspect the new report and verify that the readers are ready. After approval,
use the same arguments with `release publish` and an explicit edit limit.

```sh
pypoe release publish --patch BUILD --topic gem --state-dir releases --reviewed reviewed.jsonl --limit 1
```

The selection only narrows the comparison. PyPoE rebuilds the proposed edits
from the client and reads live pages before saving. It checks every selected
page ID, revision and both article texts. A mismatch or missing target blocks
the whole selection before login. Recheck the diff before retrying. Already
current pages need no save, so the same selection can resume after the pilot.
Check the pilot's saved revision, rendered page and Cargo rows first. A larger
`--limit` bounds the next batch. `--batch-size` controls how often saves are
verified.

Choose explicit article topics. A selection containing new pages requires
`--create` on both commands. Review site upgrades separately. The selection
cannot include reader installation, table activation or manual Lua drafts.
Without `--reviewed`, the full requested release scope remains eligible.

## Compare against a saved wiki

```sh
pypoe wiki audit --live --output-dir audit
pypoe release preview --offline --patch BUILD --data-dir CLIENT_DIR --wiki-snapshot audit/pages.jsonl.gz --topic item
```

The audit reads the live wiki into an empty directory. See `report.json` and
`issues.jsonl`. Keep the SQLite cache (`--cache-file FILE`) for incremental reads
or recovery after an interrupted import. Use `wiki audit --wiki-snapshot FILE`
to inspect a local capture instead of using `--live`. With the matching local client,
the second command can preview offline. Use one complete capture, not
concatenated runs. Replay rejects empty files, duplicate titles (including
space/underscore variants) and repeated positive page IDs. Pages omitted
from a partial capture can still look missing. Snapshots cannot be published.

## Credentials and recovery

For publishing, enter an approved MediaWiki Bot Password login (`Account@Bot`)
and its password at the hidden password prompt. For unattended runs, supply
`PYPOE_BOT_USER` and `PYPOE_BOT_PASSWORD` through a secret manager and add
`--no-input`. Keep credentials out of plans and shell history.

**Edits are saved individually.** A failure can leave earlier edits live.
Inspect the wiki before retrying. Reapplying a saved item plan recognizes
already-applied text and refuses unexpected revisions. For releases, retain
the same output root, including the SQLite baseline and the build's
`edits.jsonl` journal. Compare attempts with the live history and preview
again before resuming.
