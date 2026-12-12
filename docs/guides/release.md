# Update PoE2Wiki on patch day

## Install once

Use Python 3.11 or newer. Install into a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install 'PyPoE @ git+https://github.com/Project-Path-of-Exile-Wiki/PyPoE.git'
```

Use the release or checkout your wiki team has approved for the patch. From
that checkout you can run `uv run pypoe` instead.

## Update a page

```bash
pypoe update preview "Crude Bow" -o edits.json
```

Preview uses PoE 2 build `1.0.0.1` unless you pass `--patch BUILD`. It checks or
downloads the data, identifies the item from the article metadata and shows the
diff without logging in. Omit `-o edits.json` for a read-only diff with no plan.
After reviewing the saved changes, explicitly publish them:

```bash
pypoe update publish edits.json
```

The guided updater handles already-existing base-item
articles that have a single identifiable `{{Item}}` block. It updates
reviewable mechanical fields, not every field in the export. It does not
create pages, replace article prose, delete old fields, rebuild Cargo tables
or purge caches. Ambiguous articles and fields that need manual review are
not overwritten. Quality fields are also left out by default: their displayed
text can describe effects that the numeric fields cannot represent. To select
specific supported fields, repeat `--field NAME` for each one. Include all
related fields that differ; if the change requires removing a field, use the
wiki editor.

If you choose to publish, enter your approved MediaWiki Bot Password login
(e.g. `Account@Bot`) and its password at the hidden prompt. No server-admin
access is required. PyPoE stores no password on disk. Check the resulting
wiki diff, rendered article, and relevant lists or Cargo rows before moving
on to more pages. If the wiki page changed after preview, re-run the preview
rather than overwriting the intervening edit.

## Update a gem

Run `pypoe gem export NAME --patch BUILD -o DIR` to generate the compact
infobox and art. Use the [gem audit](poe2-skill-rendering.md#verify-a-build-before-updating-articles)
before updating articles, then merge the verified infobox in the wiki editor.
For each patch, compare against the previous reviewed report with
`pypoe gem check --patch BUILD --baseline reviewed.json --fail-on-change -o candidate.json`.
Investigate differences before replacing the baseline. `pypoe update` does not write gem articles.

## Multiple pages or automation

Pass explicit titles. A saved plan contains only the reviewed edits, not your
credentials. Use files you created and reviewed yourself:

```bash
pypoe update preview "First page" "Second page" -o patch.json
pypoe update publish patch.json
```

Applying a plan checks the original revisions and verifies the saved text.
It does not re-extract or regenerate the diff from game files. Plan application
is not a transaction across pages: if a request fails, previously confirmed
edits are not rolled back. Inspect the error and the wiki. Reapplying the same
plan recognizes already-applied text and refuses unexpected revisions. For
noninteractive application, provide `PYPOE_BOT_USER` and `PYPOE_BOT_PASSWORD`
through your secret manager or environment; no password command-line flag is
needed. Use `update publish PLAN --no-input` to disable credential prompts.

## Other tasks

- `pypoe gem export "Falling Thunder"` prints the same compact gem infobox
  without the art package. Redirect stdout to save just the wikitext. It never writes to the wiki.
- `pypoe data download X.Y.Z.BUILD` downloads and verifies a build for offline work.
- `pypoe settings` shows your local settings.
- `pypoe export all --patch BUILD` runs the release export suite offline. Add
  `-o DIR` to save the generated files for review.
- `pypoe export --help` lists the local builders. `pypoe data --help` shows
  how to download data, find table names and generate schemas.

If downloading succeeds but an exporter cannot read a changed game table, stop.
Use a release with a schema that supports the new build before publishing.
