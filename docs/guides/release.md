# Updating PoE2Wiki

These live comparison, approval and publishing workflows are historical
workflows from the former Python CLI/TUI. In this native build, live wiki
routes return the native-build unavailable error. The [native offline
maintainer](maintainer-agent.md) still reviews captured sources but cannot
publish. Commands below use the native `blood/pypoe_blood` binary.

Start with **Wiki → Compare pages** in `blood/pypoe_blood tui`. Pick the topic and check
the build. Comparing saves a local report. Publishing requires a separate
decision about exactly which changes to send.

Repeating a comparison with the same settings in the same TUI session can
reopen the last completed result. **Cached** shows its age when opened and
means zero new wiki requests. Press **F5** on a cached result to compare
again immediately. Live results expire after five minutes. Downloaded copies
can be reused while the local inputs stay unchanged. A change to the build,
snapshot, account, comparison options or publication history starts a new
comparison. Marked rechecks and publishing always run separately.

| Goal | Start in the TUI | CLI topic or command |
| --- | --- | --- |
| [Fix missing modifiers](#fix-missing-base-item-modifiers) | Missing item modifiers | `--topic implicit --create` |
| Check a few items | Base items | `--topic item --page "Crude Bow"` |
| Check a whole topic | Compare pages | `--topic gem`, `--topic passive`, `--topic area` or `--topic mod` |
| [Check missing PNGs](#check-and-upload-artwork) | Artwork | `--topic artwork` |
| Check data modules | Lua modules | `--topic module` |
| Compare the client table catalogue | Game tables | `--topic data` |
| Inspect the wiki or its readers | Offline copies or local exports | `wiki audit` or `site export` |

For a draft alone, see [local exports](export.md). Fix mismatched game
schemas and confirm the exact client build before reviewing edits.

## Review a release

1. Choose **Game data** and check the build. Open **Wiki → Compare pages**.
2. Select a topic. **Include new pages** also proposes missing pages.
   Check the source and account, then compare. An offline copy is useful for
   investigation. Publishing always requires a live comparison.
3. Press **Enter** on a title to see the changes. Check warnings. Type to filter,
   use **↓** to return to the list and **Esc** to clear the filter.
4. Use **Space** or the checkbox to mark a change. **Mark all** covers all
   matching pages. Filtering keeps existing marks. **Show hidden marks** reveals
   them. **Save review** stores marks locally for **Wiki → Review history**.
5. To publish, sign in under **Settings → Wiki account**. Use **Tab** to reach
   the actions and choose the action listing the edits and uploads. Check
   the site, build, account, titles and files. Cancel is selected initially.
   Choose Publish to confirm. **Esc** returns without sending changes.
6. Read the result for each title. A saved page can still need verification.
   Check the [recovery steps](#credentials-and-recovery) before retrying.

For gems, [check the build and readers](poe2-skill-rendering.md) first.

### From the command line

The same steps work in a terminal. In these examples, replace `BUILD` with
the client build. Replace `RUN` with the comparison folder printed by PyPoE.
Quote paths and titles containing spaces.

```sh
blood/pypoe_blood wiki compare --live --patch BUILD --topic item --page "Crude Bow"
blood/pypoe_blood wiki review RUN
blood/pypoe_blood wiki review RUN --page "Crude Bow"
blood/pypoe_blood wiki review RUN --approve "Crude Bow"
```

Repeat `--page` to compare several titles. On an existing item, use
`--field physical_damage_min --field physical_damage_max` to restrict the
proposal. Review related fields together. A historical page, bot restriction,
ambiguous identity or missing partner in a range can block a change.

Repeat `--approve` to select more titles, or inspect the full comparison with
`--diff` and use **`--approve-all`** once for every eligible proposal. Use
`--approve-marks FILE` for saved TUI marks. Warnings require separate attention.
Approving only creates a local file. Offline comparisons cannot be approved.

### Publish a reviewed selection

Run the exact **`blood/pypoe_blood wiki publish APPROVAL --sha256 HASH`** line printed by
review. This is the only CLI command that writes to the site. Keep the
comparison, approval and build together. The approval pins the site, build,
scope, source digest, titles, identities, revisions, text and PNG hashes.
PyPoE signs in for the live checks and rebuilds the approved changes from
game data. If a target, revision or proposed change differs, compare again.

Use `--limit 1` for a pilot edit. For a selection containing uploads, the
limit must cover every selected edit and distinct file. Omit the limit to
send the exact selection. The default batch size is 25. Set `--batch-size 1`
to check every save before sending the next one.

PyPoE reads back saved revisions, parses articles at those revisions and
checks the matching Cargo identities. It stops before the next batch on a
conflict, parser error or missing index record. It verifies all required
data shards before changing the active catalogue. A partial selection can
stage shards alone. Activating a manifest requires approving every missing
dependency. Existing file replacements and hand-written wiki code need a
site maintainer.

## Fix missing base item modifiers

If an item shows “Modifier(s) could not be found in the database”, select
**Missing item modifiers** for the same build used for the base items.
Include new pages. The equivalent read-only comparison is

```sh
blood/pypoe_blood wiki compare --live --patch BUILD --topic implicit --create
```

Only missing modifiers referenced by exportable base items can be created.
Existing pages stay untouched. An ID already in Cargo needs investigation.
Use **Modifiers** to review updates to existing pages. Wait for Cargo to
index a new modifier, then recheck the affected item. A cached error may
persist until the wiki reparses that item.

Live base item comparisons also check classes and tags against the installed
`Module:Game` and `Module:Game/tags`. Review the Lua module comparison for
missing tags. When the tags are a recognized literal table, PyPoE can propose
additions while preserving old keys and wiki labels. Check the full diff.
Unrecognized Lua and custom reader code require a manual merge.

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
a full rollout. Run `blood/pypoe_blood site export --live --output-dir readers`. Compare
`Mod.lua.diff` with the live revision recorded in `site.json`. This is a
manual merge for a site admin. No Cargo columns change.

New drafts keep the numeric domain, add a label where IDs have changed
and include non-default client level bounds. Publishing checks representative
selected infoboxes with the live parser before writing. A missing label, ignored
bound or Lua error stops that batch. Existing articles without those parameters
keep the old display.

## Check and upload artwork

In **Compare pages**, search by article title to find matching text as well
as changes. **Text OK** covers the article fields. On supported pages a live
comparison also checks existing artwork whenever the client texture is
available. Use `--check-existing` with the CLI to request the same check.

Multi-article comparisons check the file hashes in batches. They reuse
verified wiki PNGs and previous comparisons of the same files from the
build's reports folder. An uncached difference gets a **Check art** row and
a client preview. This keeps a page comparison from requesting hundreds of
individual PNGs. Open saved results to inspect them without another wiki
read. The report separates API reads from original image requests and
counts the image checks reused from disk.

* **Art differs** means the pixels or dimensions changed. Press Enter to
  compare the client PNG and the verified wiki original side by side.
* **Check art** means the file hashes differ and the original could not be
  verified. Press Enter to see the client PNG. Check it against the original
  before replacing a file. PNG compression alone can change a file hash.
* **Artwork** can upload a missing file even when the text matches. PyPoE
  verifies uploads before editing dependent pages. Replacing an existing
  file requires a manual decision on its File page.

To check files separately, choose **Wiki → Artwork**, or use

```sh
blood/pypoe_blood wiki compare --live --topic artwork --page "Ice Nova"
blood/pypoe_blood wiki compare --live --topic artwork --draft drafts/ --allow-download
blood/pypoe_blood wiki compare --live --topic artwork --mapping icons.json --check-existing
```

Use a draft file or a resource's `--output-dir` folder from the same game
and build. PyPoE checks nested `.wiki` drafts and exported `.txt` articles
for items, areas, passives, skills, maps, masteries and Incursion rooms.
It skips files marked ` - review`, Lua and unrelated text files. You can
also pass unheld JSONL with inline draft text for the selected build.
Keep `gems.json` or `manifest.json` beside exported gems. Artwork checks
use the pinned PoE 2 build and skip held variants, even if renamed.
Regenerate older packages without review status using `blood/pypoe_blood gem package`.
Don't use a `batch export` folder, its numbered files or its index:
the files omit review flags and the index doesn't identify the build.

For example, to check PoE 1 masteries from one build:

```sh
blood/pypoe_blood mastery export --all --patch BUILD --output-dir masteries
blood/pypoe_blood wiki compare --game 1 --live --patch BUILD --topic artwork --draft masteries
```

A mapping is a JSON object such as
`{"Example.png": "Art/2DItems/Example.dds"}`. Use a real indexed texture.
PyPoE also looks for missing artwork bundles in local Steam libraries. It
only uses an installation whose index matches the selected build's SHA-256.
`--allow-download` can fetch remaining bundles from the matching game CDN.
`--check-existing` compares pixels for manual review. The report stores
source details in `artwork/plan.json` and local PNGs under `artwork/images/`.

Approve a standalone image by its exact `File:` title. A shared inventory
icon only needs one upload. Choose one filename in the TUI or supply
`--icon "Example inventory icon.png"` when approving. Check every linked
article. If an identical PNG already exists, reuse it. A reserved file page,
ambiguous texture or changed image cannot be uploaded automatically.

## Compare against a saved wiki

```sh
blood/pypoe_blood wiki audit --live --output-dir audit
blood/pypoe_blood wiki compare --offline --patch BUILD --data-dir CLIENT_DIR --wiki-snapshot audit/pages.jsonl.gz --topic item
```

Keep `report.json` beside `pages.jsonl.gz`. Only a complete live audit with
matching checksum and namespace coverage can establish that an omitted page
was missing. An incomplete snapshot leaves the target unknown. An offline
comparison never contacts the wiki or checks Cargo.

The page archive holds File descriptions. To show artwork offline, PyPoE
also checks saved artwork comparisons in the same build's reports folder.
It matches the article revision, game index and client texture. Reports link
to the checked PNGs in the original comparison folder. Keep that folder to
retain the previews. PyPoE checks each image's integrity again when you open
it. A saved check
describes the file at that time. A newer file lookup with a different hash
invalidates the earlier check. Unchecked artwork is labelled separately.

The PoE 2 game download and wiki capture prepare separate indexes of base
items and article fields. For older downloads the first comparison builds them.
These indexes live under `.cache/pypoe2/comparison-index`. Removing them
costs a rebuild. A new comparison still computes the matches, proposed edits,
conflicts and image differences for the selected inputs. Publication regenerates
the selected items from the game and looks up their current wiki revisions.

Live gem and item comparisons use smart discovery by default. Use
`--discovery exhaustive` to check every item page. Quick mode looks up titles
and can miss moved or duplicate articles. Publication also checks live revision
IDs for competing identities, reuses unchanged cached pages and reads the
actual selected edit targets. Cargo alone cannot establish page absence.

## Credentials and recovery

Use a Bot Password generated under
[Special:BotPasswords](https://www.poe2wiki.net/wiki/Special:BotPasswords).
Give it edit rights, plus creation and upload rights when needed.
Run `blood/pypoe_blood wiki login` to store a verified CLI publishing login in the OS
keyring. Remove it with `blood/pypoe_blood wiki login --forget`. For unattended runs,
use a secret manager to supply `PYPOE_BOT_USER` and `PYPOE_BOT_PASSWORD`
and add `--no-input` to the printed publish command.

Anonymous reads are the default. Set `PYPOE_READ_USER` and
`PYPOE_READ_PASSWORD` and add `--login-reader` to live comparisons, audits
or verification to use higher read limits when granted. Publication uses
the publishing account for its own checks.

**Earlier edits may already be live after a failure.** Keep the report
directory, SQLite baseline and build's `edits.jsonl` journal. To check the
attempted writes again, use the *publishing* run folder in

```sh
blood/pypoe_blood wiki verify RUN
```

If the last journal line was cut short, stop other writers and run `wiki verify`
or retry the original publication. PyPoE saves the original journal as
`edits.original.jsonl` in the new run folder before repairing the last line.
Previews leave the journal untouched. Corruption in earlier lines stops recovery.

- **Verification pending** means the expected Cargo record has not appeared
  or could not be checked. Wait for indexing and verify again.
- **Saved with errors** means the article needs investigation. Inspect the
  rendered page, its revision, dependencies and reader code.
- **Unverified** can mean the connection ended during a write. Check the
  wiki history and verify. To resume, rerun the original publish command.
  PyPoE checks earlier attempts against live state before retrying.
- **Conflict** means the target changed. Compare again and review the new
  diff. Keep editor-owned text and historical information intact.

Each run has `report.json` for counts and common causes, `coverage.jsonl`
for outcomes, `todos.jsonl` for issues and `plan.jsonl` for proposed changes.
Only an approval file and its matching digest authorize publication.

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

For live presence checks covering more than 500 artwork filenames, a high-limit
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
