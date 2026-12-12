# PoE 2 gem exports and progression rendering

Gem commands default to the exact client build `1.0.0.1`.

| View | What it is for |
| --- | --- |
| `pypoe gem inspect` | Reviewing the game record: item XP, effect timing, stat-set identities and level axes, quality and raw values. These aren't interchangeable or all suitable for the wiki. |
| `pypoe gem export` | Compact `{{Item}}` wikitext on stdout, or an art package with `-o DIR`. |
| `pypoe gem check` | Check all named gems; add `-o FILE` for JSON findings. |
| `Module:Item` and `Module:Skill` | Formatting the article and storing/querying the existing Cargo rows. The article remains the owner of the rows. |

`Module:Item` calls `Module:Skill.process_skill_data` for gems. The call
mutates the arguments for the card and stores the static skill, progression and
numeric stat rows. The standalone skill HTML it builds is stored as `skill.html`
even when the Item call doesn't return that HTML. Don't remove that render or
change the Cargo keys without auditing consumers. The main and inline item
cards also have different output contracts; one is not a drop-in cache of the
other.

## Fast offline edits

Run `pypoe gem check` once after downloading a build. It always reads client
records and, if there are no errors, also indexes rendered infoboxes for base
IDs and unambiguous base names. `pypoe gem export "Ice Nova"` can then print
one without loading the game tables. A cold lookup also saves its own result.
This speeds up editing, **not verification**: review flags still apply. The
optional `gem-exports.sqlite3` next to the download manifest can be deleted.
The cache key includes the build, language, manifest and local bundle and
exporter file stamps. `--debug`, explicit `--data-dir` and packages with `-o`
bypass it. A changed input or uncached variant requires a fresh render.

## Compact gem infobox and art package

```sh
pypoe gem export "Falling Thunder" --patch 1.0.0.1 -o falling-thunder
```

This produces one `{{Item}}` source file per selected variant, an `images/`
directory of upload-ready PNGs, and `manifest.json` recording the patch,
bundle-index SHA-256, metadata ID, variants and original asset paths. The destination must be new.
For an ambiguous in-game name use its exact metadata ID; for a single variant
of a base gem add `--effect GRANTED_EFFECT_ID`.

Supply `--data-dir DIR` alongside `--patch BUILD` to read a local client or
cache from that build. Otherwise it uses the default patch cache (populate it with
`pypoe data download BUILD`).
Missing required bundles are fetched from the official CDN for that build into
temporary storage. Neither the cache nor the wiki is written. Assets include
the inventory icon and the indexed skill icons and hover covers for the gem's
primary and additional effects. Skill icons use the existing `skill_icon` slot. Primary covers use the optional `skill_card_cover` filename. A missing file leaves the card unchanged. The build in the example is not a recommendation to publish old values.

### Edit the article, not a second data page

The only generated gem format is marked `gem_format = 3`. Identity, prose, translated
quality, and curated fields stay as named `Item` arguments. A compact table
replaces the repetitive level flags and numeric fields:

```wikitext
{{Item
    |gem_format = 3
    |name = Falling Thunder
    |gem_level_count = 2
    |gem_levels =
        level ; field             ; value
        1     ; level_requirement ; 0
        1     ; cost_amounts      ; 11
        1     ; damage_multiplier ; 140
        2     ; level_requirement ; 3
        2     ; cost_amounts      ; 13
        2     ; damage_multiplier ; 154
}}
```

The exporter separates identity, requirements, mechanics and effects, quality,
and progression with blank lines. Section numbers sort numerically, with each
heading next to its effect. Named stat lines use an explicit `<br>` where the
reader expects one. Do not remove zero values or abbreviate field names.

Base items, uniques and gems use the same `Item` layout. Keep applicable
fields explicit, even when `rarity_id` is `normal` or `active_skill_name`
matches `name`. Omit fields only when they do not apply. Translated level
text stays in `gem_level_text` whether or not its numbers match raw stats.
Editors never need to infer a default or decode a stat substitution pattern.

Each column is left-aligned under its header. The widest cell, including
the header, sets the column width. In named stat fields a `<br>` can be followed by a newline and
indentation. Keep `gem_level_text` to one physical row per level, including
any `<br>` inside its text. Do not wrap ordinary prose with leading spaces.

`gem_level_count` declares the progression records from 1 through the count
(1–200), **not** the maximum obtainable level. Omit it for no progression.
A level still exists when it has no rows. Omit absent fields and empty tables;
never add empty cells or placeholder rows. Preserve explicit zeroes. A comma-separated
list within `cost_amounts` or `cost_types` is one cell.

| Argument | Required header | One row per |
| --- | --- | --- |
| `gem_static` | `field ; value` | Fixed property, without the `static_` prefix. |
| `gem_levels` | `level ; field ; value` | Property at a particular level. |
| `gem_stats` | `level ; slot ; value ; stat_id` | Numeric stat at a level or `static`. |
| `gem_quality_stats` | `quality_type ; slot ; value ; stat_id` | Numeric quality stat, even without translated quality text. |
| `gem_level_text` | `level ; text` | Complete translated description. Further semicolons are literal text. |

```wikitext
    |gem_stats =
        level  ; slot ; value ; stat_id
        static ; 1    ; 1     ; is_area_damage
        1      ; 1    ; 6     ; spell_minimum_base_cold_damage
        1      ; 2    ; 8     ; spell_maximum_base_cold_damage
        2      ; 1    ; 7     ; spell_minimum_base_cold_damage
        2      ; 2    ; 10    ; spell_maximum_base_cold_damage
```

Rows may be reordered. Export order is static first, then ascending levels
or quality types, with slots in game order. Slots start at 1 independently
in each group. Quality types and slots are consecutive positive integers
up to 999. Do not duplicate a slot, stat ID or property within a group.
Keep level text intact, including spaces after `<br>` and trailing breaks.
The reader checks the full set of tables before storage. Row numbers in errors
start at 1 after the header, ignoring blank lines. Fix the source rather than
filling missing values with zero. Structural checks cannot determine if a
translated sentence still matches an edited numeric stat; compare both to
the same client build.

Descriptions, quality tooltip text, and multi-line prose remain named wikitext
arguments. Separate `skill_sectionN_name` and `skill_sectionN_text` arguments
hold card sections, with one stat per line. The indentation and column padding
are for editors; they do not affect parsing. Do not define the same field in a
table and as a separate argument. A `skill_sectionN_kind = support` section
appears under its own heading after quality; other sections appear before it.
`gem_min_level`, when present, defines the lower end of the tooltip range
from the engraving tier. Earlier internal levels are retained in the data.
An uncut gem needs neither level nor stat blocks. If a client record has no
primary stat-set level 1, the package keeps the available metadata, description,
quality and art but omits numbered progression rather than renumbering levels.

`Module:Skill` expands the tables into its existing input fields before
formatting and indexing. `Module:Item` expands the sections to the original
`stat_text`, using the existing infobox markup and styles. The old format and its readers remain supported;
no new table, reindex, data namespace, or server change is needed. The compact
format preserves the normal wiki projection, not every raw mechanic in the
client. Use `pypoe gem inspect` without `--article` to audit raw records.
The readers also accept formats 1 and 2 and unversioned named arguments. Gem updates are reviewed and merged in the wiki editor;
`pypoe update` does not write gem articles.

### Verify a build before updating articles

Start with a **full** download (not `--table`). It includes nested skill and
stat-set descriptions. Rerun it to repair caches made by older versions.
Keep the first reviewed report as your baseline:

```sh
pypoe data download BUILD
pypoe gem check --patch BUILD -o reviewed.json
```

On every new patch, substitute its exact dotted build number for `NEXT`:

```sh
pypoe data download NEXT
pypoe gem check --patch NEXT --baseline reviewed.json --fail-on-change -o candidate.json
```

For an existing cache, `pypoe data download NEXT --check` verifies it without
downloading. Alternatively, add `--data-dir CLIENT_DIR` to the audit to use a
complete local client. The gem package, audit and source commands reject a
cache manifest with a different build or bundle index. For a client without
a manifest, verify the build independently. Keep the report's index SHA-256
with the client version, language and exporter revision.

The audit renders and reparses each named variant. It checks effect links,
tier, level keys, requirements, resource vectors, timing, critical chance,
reservation, multipliers and the primary stat values at each projected level.
Static values are checked at every level, including when a stat disappears.
It checks standard quality in raw permille, **not** by treating alternate
bonuses as standard quality. Repeated implicit flags count as presence and
are flagged for review. Uncut gems have no skill progression to check.

- `error`: a failed export or deterministic mismatch. The command exits
  nonzero. Do not use this report as a baseline.
- `review`: inspect missing or ambiguous source data, placeholders, or
  sections that may deserve a closer look. Different effects can have the
  same text, and a stat set need not have visible text.
- `checked`: only the implemented checks passed. The audit never edits the
  wiki and does not certify translation, quality application, support
  compatibility, obtainability, or server-side behavior.

For a missing or repeated effect, compare the section headings and adjacent
lines on [PoE2DB](https://poe2db.tw/us/) as well as the client tooltip. For
example, Earthshatter's explosion has its own radius wording. Where the client
uses `statset_0.csd`, additional sets use `statset_N.csd` in source order,
falling back to the primary file if absent. A set labelled `Hidden` by ID
still occupies its slot but does not require a visible secondary section.
Do not remove a repeated value solely because it matches another section.

The `comparison` section matches `BaseItemTypes.Id` and `GemEffects.Id`
(`variant`, null for uncut gems), **not** display names, row offsets or a
potentially shared `GrantedEffects.Id` (`effect`). It lists `added`,
`removed`, `changed` and `unavailable` identities. An export failure is not
proof of removal. Inspect changed fields such as `gem_levels[14].cost_amounts`
or `gem_stats[0].some_stat`; `null` means absent, not zero. Alignment and
stat-slot renumbering alone are ignored. Only the exported fields and audit
findings are compared, not every raw mechanic or artwork change.

`--fail-on-change` also exits nonzero for added, removed or changed records,
including changes in review findings. It still writes the report. Omit it for
an informational comparison. Use an error-free **version 2 audit** in the
same language; regenerate older reports from their pinned builds. Check the
changes and outstanding reviews before promoting the candidate as the next
baseline. Never overwrite the previous report during the check.

1. Reconcile errors first. Open flagged gems with
   `pypoe gem inspect METADATA_ID --patch NEXT` (add the same `--data-dir` if used) and
   compare the exact gem/effect records, not just names, against same-build
   client tooltips. A comparison site helps find discrepancies but is not the
   source of truth. Keep the report and the verified build with the review.
2. Compare existing wiki articles by saved revision, including curated fields.
   `gem inspect --article` reports differences against the compact export
   without editing. Compare `gem_levels`, `gem_stats`, and the section blocks
   in the wiki editor. Existing articles are **not** scanned by
   `pypoe gem check`.
3. Preview representative active, support, meta, and multi-effect cards in
   Scribunto. Include high-tier leveling (Cast on Critical), inherited stat
   sets (Falling Thunder), a secondary support or minion, and a sparse record.
   Record any intentionally unsupported case rather than guessing values.

### Wiki-admin rollout

1. Preview `PyPoE/wiki/poe2/site/Item.lua` and `PyPoE/wiki/poe2/site/Skill.lua` together as
   sandbox modules with the wiki's corresponding dependencies
   (invoke `{{#invoke:Item/sandbox|main` in place of `{{Item` in a preview). Install [the stat-section stylesheet](../../PyPoE/wiki/poe2/site/gem-sections.css)
   as sanitized CSS at `Template:Item/gem-sections.css`. It adds only the
   headings, not a new skin or card layout. Upload allowed PNGs as regular
   files, using the generated names or updating the image arguments to match
   existing files.
2. Compare the old and new card, narrow-screen layout, progression, existing
   list/hover output and the same-build values. Try an active gem, a support, a
   meta gem, and a multi-effect gem. Carry forward curated fields (such as
   `release_version`, icon overrides and quality metadata), navigation and
   prose. The generated wikitext is an infobox, not a whole-article replacement.
3. If approved, deploy both backward-compatible readers and the stylesheet
   before converting articles. Roll back articles to their original `Item`
   syntax **before** reverting the readers. Only format 3 is exported.

### Bulk migration plan (not a command)

The ordinary item updater is not a gem migration tool. Do not loop over the
publisher or run one client startup per gem. Prepare **one reviewable plan**:

1. Load the verified build once. Enumerate the audited metadata/effect/variant
   identities, not localized names. Batch-read article revisions and redirects
   through the wiki API. Separate missing articles, ambiguous matches, flagged
   records, and placeholders from proposed edits. Diff only owned arguments of
   exactly one matched `Item`; retain other fields and surrounding article text.
2. Collect inventory icons, primary/secondary skill icons and hover covers.
   Reuse one client reader, decode each distinct path once and record the
   build, path, target, content hash and dimensions. Resolve redirects, check
   `imageinfo` and search existing files by SHA-1 before proposing uploads.
   Hold name collisions, alternate encodings and uncertain art associations
   for review. Never infer a cover from a similar name. Confirm bot approval,
   attribution and asset licensing with admins. A package includes cover PNGs,
   but the card needs an agreed optional display field and missing-image
   fallback in the sandbox; uploads alone do not enable covers.
3. After the reader pilot, upload only approved missing files without overwrite,
   verify their hashes, then save the corresponding reviewed articles with a
   base revision guard. Start with a handful of different gem types. Verify
   actual rendered cards, links and stored Cargo rows after jobs drain. Batch
   the remainder with `maxlag`, backoff and a resumable log of old/new revision
   IDs. Skip conflicts, stop on unexpected output and retain rollback snapshots.

## Sandbox pilot: progression columns by stat ID

The local `PyPoE/wiki/poe2/site/Skill.lua` candidate lets one progression column read
its stored numeric value rather than scrape `levelN_stat_text`. Existing
pattern columns use the old path; mixed tables are supported. This doesn't
change the infobox, published data, Cargo schema, or writes. It makes one extra
logical Cargo query only if at least one stat ID is requested, constrained to
that article, displayed level range and selected IDs.

For example, the Raise Zombie article snapshot used one **already stored**,
percent-valued stat for its Empowered Zombie bonus:

```wikitext
{{Skill progression
|c1_header = Empowered Zombies deal x% more damage with Hits
|c1_abbr = Empowered<br>Zombies More<br>Damage
|c1_stat_id = power_charged_zombie_hit_damage_+%_final
|c1_pattern_value = %d%%
}}
```

This is an alternative to `c1_pattern_extract`, not a fallback. Check the
same-build article's `levelN_statM_id`/`value` pairs and the Cargo rows before
converting a column. Values are in the units **already stored in Cargo**; no
unit, component, default value, or scaling is inferred from the ID. A missing
value displays as unavailable; zero and negative values remain numeric.
Static level 0 is not a progression row. Duplicate values for one ID and
level are an error, not a first/last-wins choice. Keep the legacy pattern for
ranges, translated composite lines and stats not indexed at each level.

### Before using it on a live article

1. Test the candidate as `Module:Skill/sandbox` on an isolated wiki or wiki
   test page with the matching dependencies (`Module:Skill/config/sandbox`
   and `Module:Game/sandbox` if sandbox routing is in use). To isolate reads,
   use `#invoke:Skill/sandbox|progression` with `page=Raise Zombie`. No article
   or Cargo save is needed to exercise the progression query on indexed data.
2. Compare the legacy pattern to the ID-based preview on the same indexed
   revision, including the first/last levels, row and column order, units,
   missing/zero values and parser reports. On preview, Cargo may still have the
   **last saved** article data, so don't assume edits to item arguments are
   reflected in the progression preview. Check ordinary legacy callers too.
3. If parity holds and the wiki team approves the module change, deploy the
   compatible reader first, then convert one verified article column. Revert
   that column before reverting the reader. Do not initialize quality Cargo
   tables, reindex the wiki, or move data off the article for this pilot.

The repository tests run the real progression function in Lua with stubbed
Scribunto/Cargo, including pattern parity, changed wording, zero, negative,
missing and duplicate values. They are not a production MediaWiki parse or
Cargo performance benchmark.

## Where to go next

For richer skill cards, continue with one **display-only** component at a time. Keep the source-backed effect/stat-set identity separate from its
heading and translated text. Keep the old indexed projection and lists stable
until there is a specific query or display that needs more detail. Don't turn
numbered fields into a new opaque encoding, invent rows from sparse source
axes, or make a separate Lua page per gem just to shorten the article source.
When working on the render internals, separate argument normalization from
HTML and Cargo writes, using parity fixtures for all three outputs before
trying to eliminate work.
