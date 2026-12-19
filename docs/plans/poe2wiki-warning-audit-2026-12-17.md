# PoE2Wiki comparison warnings — 17 December 2026

**Historical audit record.** The English `1.0.0.4.3` client build, downloaded
wiki snapshot, confirmed-edit database and generated simulation files from
this run are not retained in this checkout. Warning totals and per-topic
counts from that run cannot be verified here and were removed. The points
below record the qualitative findings and the checks recommended before
changing wiki pages.

## Scope

The run compared new wiki drafts with an offline English snapshot and local
client data using separate topic runs. Item comparison used a copy of the
confirmed-edit history, so conflicting values were flagged rather than
silently replaced. No live site requests, edits or uploads were made. Warning
records were not unique page titles, and client records could be held before
any page lookup. Several topics produced identical warning files against
earlier snapshot previews.

## Findings and recommended checks

### Passive skills

Most warnings concerned passive skills that were missing from the available
client graph while still having matching wiki titles and IDs. Some matching
pages still contained connection fields. Check these against tree versions
and variants before changing anything. The exporter also checks known
replacements, so absence from a graph does not prove that a page is obsolete.
Do not delete pages on this evidence.

Other rows concerned missing names or IDs, missing icons, missing
translations or descriptions, and stat values without IDs. Keep these client
checks separate from page conflicts.

### Gems

Many gem warnings came from missing translations or assumed zero values for
missing conditional inputs. Check display-only and conditional inputs before
trusting generated text. Other rows protected historical, unavailable or
unreleased records. The remaining rows included duplicate targets, pages
without one top-level item template, and variant mismatches. Some titles
were keyword articles rather than broken gem infoboxes.

Site-level warnings covered missing or outdated site templates and modules.
Preserve local changes when reviewing reader support.

### Base items and missing item modifiers

Item conflicts occurred when the saved wiki value differed from both the last
confirmed value and the generated proposal. Most involved disputed implicit
modifiers that referred to missing modifiers. Review modifiers first, then
reconcile edits; creating pages alone cannot clear conflicts.

Identity and class warnings often came from wiki item classes such as
`Shield` being split into client subclasses. Check class support and identity
before migration. Other reviews covered historical or unavailable records,
shared names, protected text differences, missing related records and
ambiguous data. Keep editorial detail when it conflicts with generated text.
Missing modifier pages were proposals, not warnings, and the checks did not
establish the live site's Cargo index state.

### Modifiers

All warning rows already had wiki stat text and no generated replacement.
Check translation coverage and whether those stats are still displayed before
changing text.

### Areas

A few area records were disabled or unverified, lacked IDs or names, omitted
town connections, or had unfinished or conflicting flavour text. Preserve
existing links and prose pending verification.

### Ascendancies

Several ascendancy infoboxes were commented out or lacked names. Confirm the
intended active infobox before enabling them. Other rows were update
proposals.

### Lua modules

Module warnings included missing monster references, unequal additional
count lists, missing keyword IDs and modules needing maintainer review. Do
not pair unequal lists by position. Warning rows can map to fewer distinct
titles or keys than the row count suggests.

### Game tables

Table warnings identified unindexed lookup keys and missing site modules.
Use explicit row numbers for ambiguous keys instead of the first match.
Proposed page creations are separate from these warnings.

## Other offline checks

* **Unique items:** reviews mostly recorded differences from the bundled,
  unversioned PoE 2DB reference, not proof that the snapshot was wrong. Other
  rows included ambiguous parameters, template mismatches and reference
  caveats.
* **Maintenance:** stub markers and monster pages without a matching export do
  not establish that a page is obsolete.
* **Artwork:** standalone comparison requires live access and a selection. The
  downloaded audit's wanted-file entries were not a verified list of missing
  game images.

## Follow-up verification

Repeating item comparison on the same download and confirmed-edit history
reduced item warnings while leaving the original conflicts unchanged.
Reclassifying unplaced passives and accepting unverified manual modifier text
were reverted. The module definitions for item classes still required
matching metadata IDs and rarity; proposed updates preserved the wiki class
and depended on missing client modifiers. Check these dependencies before
treating the proposals as complete repairs.

Simulation files were kept separate from upload plans. Never use synthetic
page IDs or revisions for publishing. Verify move history before renaming
pages tied to metadata ID changes.
