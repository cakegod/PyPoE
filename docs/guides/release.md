# Updating PoE2Wiki

To make a local draft, use [the guide](../../README.md#make-your-first-draft).
For live page comparisons, use the version approved for the patch. Replace
`BUILD` with the exact PoE 2 client build. If PyPoE cannot read a changed
table, resolve the schema mismatch before publishing.

| Goal | Start with | What can write to the wiki |
| --- | --- | --- |
| [Fix missing modifiers](#fix-missing-base-item-modifiers) | `release preview --live --topic implicit --create` | Creates only missing base item modifiers after confirmation |
| Review specific base items | `wiki preview --live` | `wiki apply` applies a saved plan |
| [Check artwork](#check-and-upload-artwork) | `wiki assets --live` | `wiki upload-assets` uploads selected missing files |
| Compare a whole topic, including gems | `release preview --live --topic TOPIC` | `release publish` makes a fresh comparison and applies eligible edits |
| Inspect the wiki or its readers | `wiki audit` or `site export` | Neither command publishes |

## Fix missing base item modifiers

If a base item shows “Modifier(s) could not be found in the database”, open
**Wiki → Compare pages → Missing item modifiers**. Choose the same patch you
used for the items and compare live. Review the proposed creations, mark the
ones you want and confirm publishing. Existing pages stay untouched.

The equivalent read-only check is

```sh
pypoe release preview --live --patch BUILD --topic implicit --create
```

This checks the modifiers referenced by exportable base items. It skips unrelated
game modifiers and counts existing matches as `present`. Use **Modifiers** for
updates to existing pages. Wait for Cargo to index new pages, then recheck the
affected items. A cached error may persist until the item is reparsed. A message
about an invalid tag needs a separate fix in `Module:Game/tags`.

For invalid tags, run **Wiki → Compare pages → Lua modules** against the
live wiki and open the `Module:Game/tags` difference. The proposed file adds
new tags and preserves older keys and wiki labels. Have a site maintainer
check the revision and apply the additions before publishing items with those
tags. PyPoE leaves custom Lua code for a manual merge.

Live **Base items** comparisons also check the class and tags on each
matched article against the installed `Module:Game` and `Module:Game/tags`.
PyPoE checks the proposed item's modifier IDs against Cargo in batches.
Open a review row to see which class, tag or modifier needs attention.
An existing modifier article may still be waiting for Cargo to index it.
**Missing item modifiers** holds creations if Cargo already has that ID.

Publishing repeats these checks on marked rows. A failed check stops the
marked batch before any uploads or edits. Offline comparisons have no live
reader or Cargo check. Use **Compare online** before publishing.

After saving each batch, PyPoE reads back the revisions and checks whether
the wiki lists those articles in **Pages with script errors**. A listing
stops the next batch. **Saved with errors** includes the revision to inspect.
The category can lag as jobs run. Check the rendered page before retrying,
and verify representative articles even when the category is clear.

### Reviewing item descriptions

The client sometimes supplies only the introduction to a tooltip. Check
**Review** for differences in `description`, `help_text` and `flavour_text`.
These comparisons show the old and new lines separately. The publisher leaves
editor annotations and intentionally blank fields intact. A page may also have
a selectable update to other fields. Open its diff to see exactly what will change.

PyPoE records which fields matched the generated text when it confirmed the
live revision. On a later build it can propose updates to those fields if the
wiki text still matches that record. A shorter list of lines goes to review.
Only a live publishing run updates the record. Keep the same reports folder
between builds. Older reports without this evidence still protect existing text.

For liquid emotions the exporter reads the jewel outcomes and their modifier
ranges, including Time-Lost jewels, Diamond outcomes and fractured alternatives.
If the article contains exactly the client introduction, the comparison offers
to append the missing list. It can also refresh roll ranges when all other
wording and markup match, even on a first run. Check the outcome lines in
**Wiki → Compare pages → Base items** before marking the changes.
Incomplete outcome data holds the draft for review.

### Before a full modifier update

PoE 2 changed several numeric modifier domains in 1.0. Keep old articles
readable by installing the small display change for `Module:Mod` before
a full rollout. Run `pypoe site export --live --output-dir readers`. Compare
`Mod.lua.diff` with the live revision recorded in `site.json`. This is a
manual merge for a site admin. No Cargo columns change.

New drafts keep the numeric domain, add a label where IDs have changed
and include non-default client level bounds. Publishing checks representative
selected infoboxes with the live parser before writing. A missing label, ignored
bound or Lua error stops that batch. Existing articles without those parameters
keep the old display.

## Review specific base items

```sh
pypoe wiki preview --live "Crude Bow" --save-plan edits.json
```

This example uses the default build shown by `pypoe gem`. Add `--patch BUILD`
for another build. Download missing game files explicitly with
`pypoe build download --patch BUILD`. Preview reads the live article and
checks your local cache. It needs no login and makes no edit. The article requires
a single `{{Item}}` with a clear metadata ID. Historical, unreleased,
bot-restricted, unique or gem articles and incomplete drafts stop the batch.
Supply more quoted titles for a batch. Omit `--save-plan` for a diff alone,
or choose a new file to save the plan.

Read the proposed changes in the terminal. Lines starting with `-` show the
current text, lines starting with `+` show its replacement, and unmarked
lines give context. `edits.json` is a saved plan for PyPoE. Keep it unchanged.
Repeat `--field NAME` to narrow the mechanical changes. If both damage or
defence bounds changed, include both `_min` and `_max`. PoE 2 supplies a single
value per defence, so unequal defence bounds need manual review. Check quality
text manually, since the numbers may omit an effect. Use the wiki editor for
deletions, ambiguous articles and changes to prose.

Only after reviewing a plan you created, run `pypoe wiki apply edits.json`.
This checks the original revisions and content before login, applies the
saved edits and verifies each save. If someone edited a page, preview it
again and review the new diff. Version 1 plans remain readable, but you must
preview again to publish: older previews did not check for incomplete drafts.

## Check and upload artwork

### Terminal UI

**Wiki → Compare pages** checks missing artwork during live comparisons of
gems, base items, passive skills and areas. Each change lists the number of
missing PNGs. **Enter** shows filenames alongside the text diff. **Artwork**
means the text is current and only files need uploading. **Needs art** means
a missing file needs manual attention. Open the row to see why.

**Space** marks the article and its listed uploads together. **Tab** moves to
the actions. Review the titles and filenames in one confirmation. PyPoE checks
the selected articles again, verifies each upload and then saves the text edits.
It never replaces existing files. Sharing a filename across several selected
articles requires only one upload. A failed upload stops the edits. Already
verified uploads remain on the wiki. Compare again before retrying.

**Settings → Game bundles** controls whether PyPoE can download missing
textures from the matching game CDN. Local bundles are the default. Offline
copies cannot establish live file availability. Recheck marked articles online
to include artwork.

For a standalone check, use **Wiki → Check artwork**. Supply page titles
separated by `|`, a local `.wiki` file, a directory of `.wiki` files, a saved
unheld JSONL draft batch, or a JSON mapping as described below. Select the
matching PoE 2 build first. New previews default to the configured reports
folder (`releases/`). Mark missing files with **Space**, then choose
**Review upload** to check the list before confirming. To reopen a saved
preview, choose **Open saved artwork…** (in offline mode,
**Wiki → Open saved artwork**) and enter the folder or its `plan.json` file.
Opening a saved preview does not refresh its file statuses. Offline marks
are temporary and uploading is disabled.

### Shared files

In **Comparison results**, mark your articles and choose **Choose shared icon
name…**. Select a proposed filename or type a new name such as `Vault Key`.
Review the single upload and the affected article links together. The review
includes related existing articles whose only outstanding change is that same
missing inventory icon, even if unmarked. **Esc** cancels without changing marks.
If the icon is already on the wiki under another compatible name, a live
comparison proposes a link update and skips the upload.

The following controls apply to standalone artwork checks.

- One filename referenced by multiple pages has one row with all known
  owners in this check. Conflicting client sources for that filename block it.
- Filter for `shared` to find shared references and byte-identical PNGs.
  When several missing names have the same PNG, they share a group number.
  Click `( )` or press **Space**. The chosen name
  shows `(*)`. Choosing a different name moves the mark, even if the previous
  name is filtered out. Choose the same name again to clear it. **Mark all**
  skips these choices. The CLI also rejects a duplicate batch.
  **Reuse** indicates a matching file already seen in the review or verified
  after uploading. Before uploading, both interfaces check for the same SHA-1
  elsewhere on the wiki, even outside the review. An exact match under another
  name stops the upload. A different encoding may have a different hash.
- Review the article links separately. For example, Morukoa, Rathmire and
  Sanguar Vault Keys render the same client icon in build `1.0.0.4.3`. If
  `File:Morukoa Vault Key inventory icon.png` is the chosen file, the other
  **Item** templates can point to it with `|inventory_icon = Morukoa Vault Key`.
  Use the stem only. Do not copy this item-specific syntax to unrelated templates.

### Command line

To check files while reviewing a base item, add `--assets-dir` to the item
preview. An unchanged article can still be missing its icon:

```sh
pypoe wiki preview --live "Morukoa Vault Key" --save-plan edits.json \
  --assets-dir key-art --allow-download
```

For **any mix of pages**, use the separate asset preview. It checks files
linked by the live page (including transcluded images) and also looks up
client artwork even if a template isn't displaying it yet. Supply titles,
not URLs. These examples create new folders and never upload anything:

```sh
pypoe wiki assets --live "Morukoa Vault Key" "Ice Nova" "Passive Skill:Attributes1" \
  "Area:HideoutCave" --output-dir artwork --allow-download --check-existing
pypoe wiki assets --live --draft drafts/ --output-dir draft-art --allow-download
```

- Use a downloaded PoE 2 build with its bundle index. `--patch BUILD` selects
  another build. `--allow-download` fetches missing artwork bundles from that
  build's CDN into temporary storage. Without it, missing bundles are reported
  as `unavailable`. `--live` is required even for local drafts to check wiki files.
- Repeat `--draft` for local `.wiki` files, directories of `.wiki` files, or
  individual unheld `.jsonl` batches (`build`, `title`, `text`, `status: unheld`).
  Held, match-only and other-build JSONL rows are rejected. Local drafts supply
  article identities, not live page revisions or expanded links.
- Automatic sources include ordinary item and gem inventory textures, skill icons
  and covers, passive icons and area loading screens. A client asset is not
  evidence that a particular page or variant should display it. Check the owner,
  client path and rendered PNG before publishing, especially for shared artwork.
- For other topics, including unique items without a reliable client link,
  provide an explicit mapping. Do **not** substitute a base item's artwork for a
  unique. Save a JSON object like the following as `icons.json` and pass
  `--mapping icons.json` to `wiki assets`, alone or alongside pages or drafts:

```json
{
  "Morukoa Vault Key inventory icon.png": "Art/2DItems/QuestItems/FaustusLockboxKey.dds"
}
```

The keys are wiki filenames **without** `File:`. Values must be indexed client
`Art/...dds` textures, not local pictures or URLs. A mapping supplies a source;
it cannot force replacement of a conflicting source or an existing file.

Read `plan.json` and inspect `images/`. Only `missing` entries are eligible.
`present` means the wiki has a file, not that it matches. `--check-existing`
checks the file SHA-1 for known sources (`identical`). If hashes differ, it
checks the wiki original against the reported digest and compares dimensions
and decoded RGBA pixels (`pixel_match` or `pixel_mismatch`). If that comparison
is unavailable, the file remains `present` and the plan records why. Old
`different` rows indicate unequal file hashes, not necessarily different pixels.
`unmapped` means no client source was found for a missing linked file;
`reserved` and `conflict` block ambiguous names or sources. A shared placeholder
on an article can require a separate template change; uploading never rewrites links.

After reviewing your own folder, use a [publisher login](#credentials-and-recovery)
with upload permission. Upload **before** editing the article, because a revision
change invalidates the preview:

```sh
pypoe wiki upload-assets key-art --file "Morukoa Vault Key inventory icon.png"
```

Repeat `--file` to select more, or use `--all-missing` instead after inspecting
**every** eligible image. The uploader rechecks page revisions, local hashes
and file availability before login, skips an already matching upload, and checks
each uploaded SHA-1 in groups of up to 25 files. It never requests a warning
override. A duplicate or other warning stops the run; check the wiki before
retrying. Earlier uploads may already be live. `wiki apply` does not upload
artwork; `release publish` uploads only explicitly reviewed files.

## Review a release

Start with a narrow scope. For gems, [check the build and readers](poe2-skill-rendering.md)
before changing articles.

In the [terminal browser](export.md#terminal-browser), choose a local PoE 2
build under **Game data**. Choose **Wiki → Compare pages** and pick a
[supported topic](export.md#export-a-whole-topic), such as **Areas** or
**Lua modules**. You can also type `compare areas` on Home.

- **Live PoE2Wiki** asks before reading English pages from PoE2Wiki. Check the topic,
  build and account, then choose **Compare**. Reading can be anonymous. No pages
  are edited. Reports go under `releases/` by default.
- **Wiki → Offline copies** selects a saved source, downloads pages after
  confirmation, or imports a [wiki audit file](#compare-against-a-saved-wiki).
  Copies contain page text and revisions, not game data, and live in `wiki-copies/`
  under the launch folder. Partial copies can make existing pages look missing.
  Select **Live PoE2Wiki** here to switch back. `--offline` disables live operations.
- The Compare form sets topic options such as **Article matching**, **Include new
  pages** and **Reports folder**. Changing options makes no requests.
- Open differences with **Enter** or click a title. Use **←→** to change pages.
  In article and artwork reviews, type to filter by name or status. Words can
  appear in any order. Press **↓** for results, **Tab** for actions or **Esc**
  to clear the filter. Check **Warnings** even when a comparison finished. **View reports** opens local files including coverage and Lua drafts.

### Select and publish from the TUI

1. Press **F2** and open **Wiki account** to sign in with edit rights.
   New pages require creation rights and PNGs require upload rights.
   Returning to review preserves your marks.
2. Click the checkbox or press **Space** on each proposed change. **Actions →
   Mark all** marks matching articles across pages and switches to **Unmark all**.
   Filtering keeps previous marks. **Show hidden marks** reveals selections
   outside the filter. Warnings cannot be marked.
3. Press **Tab** and choose the action listing your edits and uploads. Check
   all titles, files, the build and account. **Cancel** is selected. Use **↓** then **Enter**
   to confirm public edits, or **Esc** to return without saving a selection.
4. Check the result for each title. The CLI regenerates the marked changes
   and checks their current revisions before writing. It uses the actual reviewed
   title, including renamed items. For items and gems, it also checks the item
   index for competing game IDs. A possible duplicate or an unclassified page
   may need a separate read. Gem changes also check the wiki's rendering code.
   **Esc** returns to the review with verified edits removed. An unverified edit
   may have reached the wiki. Inspect the live page before trying again.

**Save review** is optional. **Wiki → Review history** restores saved marks
locally. Offline and reopened reviews cannot be published directly. Choose
**Compare … online** and confirm to recheck selected changes. Review the new
comparison before publishing.

For the same live comparison from the command line, run

```sh
pypoe release preview --live --patch BUILD --topic gem --state-dir releases
```

Gems and base items share `Template:Item` and can have renamed or duplicate
articles. Only new live comparisons of these topics need a discovery choice.
Offline comparisons use the saved pages; reviewed item rechecks always check
the full item index. Other article topics and Lua modules use page titles.

For live gem and base item comparisons, cycle **Article matching** with Enter or pass
`--discovery smart|quick|exhaustive` to `release preview --live --topic gem`
(or `--topic item`):

- **Smart** (default) checks the live item index against Cargo classifications
  and game metadata IDs. It retains unclassified pages, checks other game
  titles directly and falls back to Exhaustive if Cargo is unavailable.
  Cargo can lag behind edits. Use Exhaustive to investigate missing matches.
- **Quick** (CLI only) reads game titles directly. It can miss renamed or duplicate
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
- **Preview game tables** builds the local catalog first, then compares data
  modules by content hash. The two counters measure different things: client
  tables and Wiki modules. A live check can take several minutes because modules
  are read in paced groups of up to 50 small or 20 full-size modules. **Include new pages** proposes the first
  catalog when the wiki has none. For that preview, one complete, empty listing
  under `Module:PyPoE/data/` can replace individual lookups. Publication always
  checks the targets. Saved snapshots can omit the immutable data shards, so use a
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
and after text. A row can include an `uploads` list of missing PNGs with
checksums. Review those filenames too. Remove unwanted rows without editing
the remaining rows. For missing local game bundles, `--allow-download`
permits the matching CDN downloads during preview and publication.

Run the same comparison with the selection. For example, to check an existing
gem article before a one-page pilot, run

```sh
pypoe release preview --live --patch BUILD --topic gem --state-dir releases --reviewed reviewed.jsonl
```

Inspect the report and verify that the readers are ready. Only after approval,
replace `release preview --live` in the command above with `release publish`
and set `--limit` to cover the text edits plus distinct PNG uploads.
For example, one article edit with two missing PNGs needs `--limit 3`.
An artwork-only row uses no page edit. Keep the same build, topic, report
location and reviewed file.

The selection only narrows the comparison. PyPoE rebuilds the proposed edits
from the client and reads live pages before saving. It checks every selected
page ID, revision and both article texts. The publisher signs in for these reads.
A mismatch or missing target blocks the whole selection before PyPoE requests
an edit token. Recheck the diff before retrying. Already
current pages need no save, so the same selection can resume after the pilot.
Check the pilot's saved revision, rendered page and Cargo rows first. A larger
`--limit` bounds the next batch. `--batch-size` controls how often article and PNG saves are
verified (default 25). Use 1 for immediate verification. An upload warning stops
the group immediately; a checksum mismatch stops the next group and any dependent
article edits. For five or more pending uploads, high-limit sessions check for
duplicate hashes against a fresh live image listing before the first upload.

Choose explicit article topics. A selection containing new pages requires
`--create` on both commands. Review site upgrades separately. The selection
cannot include reader installation, table activation or manual Lua drafts.
For a reviewed run, `direct_lookups` in `report.json` counts article title
lookups before editing. For gems and items, `item_index.downloads` counts
pages fetched to check identities. Reviewed previews and publishes check
the full `Template:Item` index against live revision IDs, even when Cargo
says a page is unrelated. The first run can fetch many pages; later runs
reuse unchanged revisions. A cached revision cannot supply a public edit.
PyPoE reads each marked target directly, then verifies each saved revision.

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
your OS keyring, run `pypoe wiki login`. Interactive `wiki apply`, `wiki upload-assets`
and `release publish` reuse it unless you provide credentials through the environment.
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

Anonymous reads are the default. Open **Settings → Wiki account**:

1. Choose **Create Bot Password in browser** to open [Special:BotPasswords](https://www.poe2wiki.net/wiki/Special:BotPasswords).
   For comparisons only, use basic and high-volume API access if available.
   Grant edit rights only if you intend to publish with this login.
2. Enter `Account@Preview` and the generated Bot Password, not your account
   password. Press **Enter** for this session only, or toggle **Remember login
   in OS keyring** with **Space**, then choose **Sign in**. Check the account and confirm before connecting.
3. On the next online launch the TUI verifies the saved account in the background.
   You can keep browsing. If verification fails, reads remain anonymous. Open
   **Settings → Wiki account** to retry or choose another account.
4. **Sign out** switches to anonymous reads for the rest of this session without
   deleting the login. To stop automatic sign-in on future launches, choose
   **Manage saved login** and confirm deletion. `pypoe --offline tui` skips
   both the keyring lookup and sign-in.

For the CLI, set `PYPOE_READ_USER` and `PYPOE_READ_PASSWORD` and add
`--login-reader` to `release preview --live`, `wiki preview --live`, `wiki assets --live` or `wiki audit --live`.
The TUI shows the active account before downloading an offline copy. Downloads
and live comparisons reuse checked revisions in `wiki-copies/revisions.sqlite`.
For the CLI, `--cache-file` sets the revision cache for audits and releases.

### Wiki sessions in the TUI

Sign in once per launch, either manually or with a remembered login. To use an
account from the environment, explicitly choose it in the sign-in form and
confirm. Live comparisons, downloads and confirmed publications share that
account's authenticated session. Separate CLI jobs send requests through a
private connection to the TUI. They receive neither the Bot Password nor the
session cookies. Sign out, change accounts or close the TUI to end the session.
The OS keyring stores the remembered login, not a session cookie.

If the wiki reports that a comparison or download has lost its session, PyPoE
tries to sign in again once for that request. It repeats the read only if the
account and permissions still match. Otherwise the task stops rather than
silently switching to anonymous access. Open **Settings → Wiki account** to
sign in again.

Publication still requires separate confirmation. The TUI checks the reviewed
selection and only obtains an edit token after preflight. It does not sign in
again or replay edits on session expiry. Check the report and live history for
any edits already made before starting a new comparison.

PyPoE checks the session's `apihighlimits` right, not your account name or group.
If granted, batches can contain up to 500 page IDs instead of 50 and index
requests up to 5,000 instead of 500 entries. URL length, response size and wiki
limits can reduce these numbers. Read pacing is unchanged. Check
`read_batch_limit` in `report.json` to see which limit applied. Signing in to compare
does not request an edit token or authorize publication.

`wiki_requests` in each live release report counts logical API reads, authentication
calls, edits and uploads. `elapsed_ms` includes pacing, network time and retries.
Retries count as part of the original request, and the TUI session handshake is
not a wiki request.

Publication asks for the account's edit and upload limits with the edit token.
Writes remain serial, with a minimum interval of half a second and a one-second
fallback when no quota or exemption is reported. Slower quotas take precedence.
An explicit rate refusal increases the wait. `apihighlimits` alone does not speed
up writes, and an uncertain write is never replayed automatically.

For a high-limit live preview of more than 500 modifiers, passive skills or areas
(one topic at a time), PyPoE checks the namespace revision index and downloads
only new or changed pages. The first run populates the cache. Check
`namespace_index` in `report.json` for candidate, cache hit and download counts.
Redirects and unusual titles still use direct wiki lookups. Reviewed selections
and publishing do not use this shortcut.

For live release previews checking more than 500 artwork filenames, a high-limit
session reads the wiki's current image names and SHA-1 hashes in bulk. It uses
that list for shared-icon suggestions, checks unlisted names directly for
reserved pages. `artwork.indexed_images`
in `report.json` shows how many files were indexed. Publication still checks
selected files directly.

For up to 15 minutes, repeated high-limit previews can reuse large image or game
namespace indexes in the SQLite revision cache. The same account must confirm a
complete recent-change feed with no related edits or log events. A stale or
inconclusive index requires a fresh listing. `reused_indexes` lists the namespace
IDs reused (6 for files). This shortcut never applies to publishing or reviewed
selections.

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
