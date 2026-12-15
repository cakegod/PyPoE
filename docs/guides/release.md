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

In the [terminal browser](export.md#terminal-browser), choose a local PoE 2
build under **Game data**. Type `wiki` on Home and press **Enter**. Choose a
[supported topic](export.md#export-a-whole-topic), such as **Areas**, to start
a comparison immediately. Choose **Advanced** for Lua modules or game tables.

- Check the source on the Wiki screen. **Live wiki** reads current English
  pages over the internet. **Bot login** is optional for comparisons.
  Choose **Offline wiki copies** to download pages or import a
  [wiki audit file](#compare-against-a-saved-wiki). Copies contain page text
  and revisions, not game data, and live in `wiki-copies/` under the launch
  folder. Partial copies can make existing pages look missing. `--offline`
  disables live reads and downloads.
- To change defaults first, choose **Comparison settings** and the topic.
  Select a source and options, then choose **Compare**. Each run saves its
  reports under `releases/` unless you change **Reports**. No wiki edits
  are made. **Details** shows full paths.
- Successful comparisons open the changes directly. Type to filter titles;
  **Enter** opens a difference. **←→** changes pages. Review the full diff,
  not just the named fields. Check problems even if the comparison finished.
  **More options** opens warnings and reports, including coverage and Lua drafts.

### Select and publish from the TUI

Gems, base items, modifiers, passives, areas and ascendancies share these
controls. **Include new pages** proposes creations. **Scope** can limit the
comparison to a saved review for the same topic and build.

1. Press **Space** on each change to mark it. **More options → Mark all**
   selects matching articles across all filtered pages. Filtering does not
   unmark previously selected articles. Problems cannot be marked.
2. Move **↓** past the last article or press **Tab** to reach the actions.
   Choose **Publish marked** with **Enter**. Check the titles, edit count,
   build and account. No separate save or edit limit is needed.
3. **Cancel** is selected by default. Choose **Publish live edits** with
   **↓** and **Enter**, or press **Esc** to return without saving a selection.
   If prompted, choose **Bot login** and sign in with edit rights (and page
   creation rights for new pages). A complete `PYPOE_BOT_USER` and
   `PYPOE_BOT_PASSWORD` pair takes precedence over the session login.
4. Check the verified saves and any errors. The CLI regenerates the proposed
   edits and checks selected revisions before writing. Areas, modifiers,
   passives and ascendancies look up only the reviewed titles. Items and gems
   still require broader identity checks to detect duplicates and renames.

After publication, **Esc** returns to the review. Verified saves are removed
from the pending changes; unverified changes stay marked. Check the live pages
and any errors before retrying.

**Save marks locally** is optional. **Review history** on Home restores saved
marks. Offline and reopened reviews cannot be published directly. With network
access, choose **Resume review** to recheck selected changes live. Review the
new comparison before publishing.

For the same live comparison from the command line, run

```sh
pypoe release preview --live --patch BUILD --topic gem --state-dir releases
```

For live gem and base item comparisons, cycle **Discovery** with Enter or pass
`--discovery smart|quick|exhaustive` to `release preview --live --topic gem`
(or `--topic item`):

- **Smart** (default) checks the live item index against Cargo classifications
  and game metadata IDs. It retains unclassified pages, checks other game
  titles directly and falls back to Exhaustive if Cargo is unavailable.
  Cargo can lag behind edits. Use Exhaustive to investigate missing matches.
- **Quick** reads game titles directly. It can miss renamed or duplicate
  articles. Don't rely on it to decide whether to create a new page.
- **Exhaustive** checks every nonredirect article using `Template:Item`.
  Publishing always performs its own full identity checks.

Smart and Exhaustive check live revisions on every run. The first run caches article text in `wiki-pages.sqlite3`
under the PoE 2 cache directory. Later runs reuse it only when the page ID,
title and revision still match. Interrupted downloads resume from saved batches.
Titles outside the index are still looked up live.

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
  **Preview game tables** uses **Include new pages** to propose the first catalog when the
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
and its password at the hidden password prompt. To save a verified login in
your OS keyring, run `pypoe wiki login`. Interactive `wiki apply` and `release
publish` reuse it unless you provide credentials through the environment.
Run `pypoe wiki login` again to replace it or `pypoe wiki login --forget` to
remove it. No credentials are saved to a file if the keyring is unavailable.

For unattended runs, supply
`PYPOE_BOT_USER` and `PYPOE_BOT_PASSWORD` through a secret manager and add
`--no-input`. Keep credentials out of plans and shell history.

**Edits are saved individually.** A failure can leave earlier edits live.
Inspect the wiki before retrying. Reapplying a saved item plan recognizes
already-applied text and refuses unexpected revisions. For releases, retain
the same output root, including the SQLite baseline and the build's
`edits.jsonl` journal. Compare attempts with the live history and preview
again before resuming.

### Optional higher read limits

Anonymous reads are the default. In **Wiki tools**, open **Bot login**:

1. Choose **Create Bot Password in browser** to open [Special:BotPasswords](https://www.poe2wiki.net/wiki/Special:BotPasswords).
   For comparisons only, use basic and high-volume API access if available.
   Grant edit rights only if you intend to publish with this login.
2. Enter `Account@Preview` and the generated Bot Password, not your account
   password. Press **Enter** for this session only, or toggle **Remember login
   in OS keyring** with **Space**, then choose **Sign in**.
3. Next time, choose **Sign in** for the saved account. **Sign out** switches
   to anonymous reads without deleting it. Choose **Manage saved login** and
   confirm deletion to remove it.

For the CLI, set `PYPOE_READ_USER` and `PYPOE_READ_PASSWORD` and add
`--login-reader` to `release preview --live`. The TUI also accepts these
settings: leave the masked field blank to verify the configured account.

PyPoE checks the session's `apihighlimits` right, not your account name or group.
If granted, batches can contain up to 500 page IDs instead of 50 and index
requests up to 5,000 instead of 500 entries. URL length, response size and wiki
limits can reduce these numbers. Request pacing is unchanged. Check
`read_batch_limit` in `report.json` to see which limit applied. Reader login
does not request an edit token or use the publishing credentials.

### Start with a trusted XML dump

If you have a current English PoE2Wiki MediaWiki XML export, choose **Seed
from XML** on a live Smart or Exhaustive gem or base item comparison. From the
CLI, add `--seed-dump pages.xml.bz2` to a live gem, item or TODO preview. Plain
XML and `.gz` are also supported. Use only a trusted source: page identifiers
are checked, but the file is not a signed copy of the wiki.

This is a one-time import into the preview cache. Leave the field empty on
later runs. The live index must still confirm each page ID, namespace, title
and revision. Missing and stale pages are downloaded normally. An import
replaces the previous seed, not live downloads. Publishing and wiki audits
never read the seed. This is separate from **Offline copy** (JSONL).
