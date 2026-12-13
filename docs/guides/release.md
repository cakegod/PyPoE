# Updating PoE2Wiki

To make a local draft, use [the guide](../../README.md#make-your-first-draft).
For live page comparisons, use the version approved for the patch. Replace
`BUILD` with the exact PoE 2 client build. If PyPoE cannot read a changed
table, resolve the schema mismatch before publishing.

| Goal | Start with | What can write to the wiki |
| --- | --- | --- |
| Review specific base items | `update preview` | `update publish` applies a saved plan |
| Compare a whole topic, including gems | `update run --only TOPIC` | `update run --publish` makes a fresh comparison and applies eligible edits |
| Inspect the wiki or its readers | `update audit` or `update site` | Neither command publishes |

## Review specific base items

```sh
pypoe update preview "Crude Bow" -o edits.json
```

This example uses the default build shown by `pypoe gem`. Add `--patch BUILD`
for another build. Preview reads the live article before downloading missing
game data. It needs no login and makes no edit. The article requires
a single `{{Item}}` with a clear metadata ID. Supply more quoted titles for
a batch. Omit `-o` for a diff alone, or choose a new file to save the plan.

Read the proposed changes in the terminal. Lines starting with `-` show the
current text, lines starting with `+` show its replacement, and unmarked
lines give context. `edits.json` is a saved plan for PyPoE. Keep it unchanged.
Repeat `--field NAME` to narrow the mechanical changes and
include related fields together. Check quality text manually, since the
numbers may omit an effect. Use the wiki editor for deletions, ambiguous
articles and changes to prose.

Only after reviewing a plan you created, run `pypoe update publish edits.json`.
This checks the original revisions and content before login, applies the
saved edits and verifies each save. If someone edited a page, preview it
again and review the new diff.

## Review a release

Start with a narrow scope. For gems, [check the build and readers](poe2-skill-rendering.md)
before changing articles.

```sh
pypoe update run --patch BUILD --only gems -o releases
```

Open the run directory printed at the end. Read `report.json` for completion
and totals, `todos.jsonl` for problems, `coverage.jsonl` for page decisions,
and `plan.jsonl` for before and after text. These files record the comparison.
**Publishing a release compares live revisions again.** It does not replay
`plan.jsonl`. Use the saved-plan workflow above when you need approval of
specific base-item changes.

- Keep `--only` explicit. Omitting it selects all topics. `--create` includes
  new articles and the first table catalog. Updating an existing catalog can
  also create data modules, which must be verified before activation.
- Inspect reader changes with `pypoe update site --check -o site`. Review the
  diffs and installation order in `site.json`. Merge local customizations
  manually. `--install-site` on a release includes missing readers and known
  upstream upgrades.
- After approval, repeat the scoped run with `--publish --limit 1` for a pilot.
  The limit includes site edits. Check the saved diff, rendered article and
  affected lists or Cargo rows before increasing it. Saves are verified in
  batches. A blocked topic does not prevent other topics from publishing.

## Compare against a saved wiki

```sh
pypoe update audit -o audit
pypoe update run --patch BUILD --data-dir CLIENT_DIR --snapshot audit/pages.jsonl.gz --only items
```

The audit reads the live wiki into an empty directory. See `report.json` and
`issues.jsonl`. Keep the SQLite cache (`--cache FILE`) for incremental reads
or recovery after an interrupted import. With the matching local client,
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
