# Checking PoE 2 gems

For one draft, run `pypoe start` and choose **3**. For repeat work,
[set up the command](export.md#set-up-the-command), then use `pypoe gem find ice`
to find the exact name. Save an offline copy with
`pypoe gem export "Ice Nova" -o ice-nova.wiki`.

Use the full client download for gem work. A single-table download can omit
skill descriptions and stat sets. Replace `BUILD` with the dotted client
version, or use `pypoe gem` to find the default build.

```sh
pypoe build download --patch BUILD
pypoe gem check --format json --patch BUILD -o candidate.json
pypoe gem inspect "Ice Nova" --patch BUILD
pypoe gem export "Ice Nova" --patch BUILD
```

Add `--data-dir DIR` to the gem commands to use a local client. Verify its
build independently if it has no cache manifest. Keep the build, index hash,
language and exporter revision with the review.

## Compare patches

`gem check` prints a summary by default. Choose `--format json` for the
complete report, whether printing or saving to a file. It renders and reparses each named variant. It checks projected
mechanics against client records. An **error** means the export failed or a
value disagreed. Investigate **review** findings against the client tooltip.
**Internal** records have a placeholder, playtest, removed or untranslated
primary skill. The report retains them with a reason and the release planner
leaves them out. A passing check cannot establish obtainability,
translation quality, artwork or the contents of a live article.

For multi-effect skills, the audit compares each block against its own source
stat set before the client display order combines or hides duplicate blocks.
Distinct named effects can share a line such as damage conversion. Identical
blocks, ambiguous headings or lines without a matching source still need
review. When a stat set has no visible section, check `unaccounted_owners`
in the finding against the client. A trigger flag or movement control may
have no tooltip. Keep unresolved numeric effects and untranslated labels
out of the release until the client text is confirmed.

Save the complete, error-free output of `pypoe gem check --format json` as
`reviewed.json`. Filter a copy for review. A targeted wiki export covers only
the requested gems and cannot serve as a baseline. PyPoE checks the build,
language, identity of each variant, findings and status totals before
comparing patches. If the file is incomplete, regenerate it from the original
build. Download the next build and compare in the same language.

```sh
pypoe gem check --format json --patch BUILD --baseline reviewed.json --fail-on-change -o candidate.json
```

This still writes the report when changes cause a nonzero exit. The comparison
matches `BaseItemTypes.Id` and `GemEffects.Id` (the variant). Multiple variants
can share a granted effect. Uncut gems have no variant. Check unavailable
records before treating anything as removed. A missing value differs from zero.

## Review an article

`pypoe gem find` lists draft choices. For Vaal gems it shows only default-colour
variants. Use `pypoe gem inspect --id Metadata/...` with the base metadata ID to see the raw
source, including variants that do not produce a draft.

For ambiguous names, copy the full label from `pypoe gem find` or use the
exact base metadata ID with `--id`. Add `--effect ID` to
`gem export` to select a granted effect. Compare an unmodified UTF-8 article
with the same build and supply the revision you copied.

```sh
pypoe gem inspect "Ice Nova" --patch BUILD --article article.txt --base-revision 12345
pypoe gem package "Ice Nova" --patch BUILD --output-dir ice-nova
```

Choose a new directory. The package includes an infobox per selected variant,
PNGs and a manifest of source assets. The native CLI loads the ImageMagick 7
MagickWand shared library only when it needs to write a PNG. Use a build with
DDS (including BC7) and PNG support; the native codec fixtures were checked on
ImageMagick 7.1.2-38. No Python or ImageMagick executable is invoked, and
ordinary text exports do not need this optional library. An image not listed in
the pinned build’s index is omitted. If a listed image’s bundle is absent
locally, packaging stops without publishing partial output; explicitly add
`--allow-download` to permit fetching that build’s bundle from GGG’s CDN. Use
`gem export` to print the wikitext offline. Preserve article prose,
navigation, release information, quality metadata and icon overrides when
merging an infobox. For batch review, use the [release workflow](release.md).

## Wiki drafts

`gem export` and `gem package` write the wiki's numbered `{{Item}}` arguments.
Read `level1 = 11` as “first row, game level 11”; its costs and stats still
start with `level1_`. Never add `max_level`: Module:Skill counts rows itself.
`static_` values apply to every level. Keep each numbered `_id` and `_value`
pair together, including zeroes. `quality_type1_stat1_id` names the first
quality stat. Additional skill sections share `stat_text` with the primary
skill, separated by `<br><br>` and headed by `<big>{{c|gem|…}}</big>`.

The audit JSON keeps separate sections and semantic level addresses for
comparison. It is not the text to paste on the wiki.

## Reading older compact drafts

In `{{Item}}` with `gem_format = 1`, keep descriptions and translated quality
as named arguments. Give each populated table its header. Omit absent fields
and empty tables, preserve explicit zeroes and avoid defining a field twice.

| Argument | Header | How to read a row |
| --- | --- | --- |
| `gem_static` | `field ; value` | Fixed property without the `static_` prefix |
| `gem_levels` | `level ; field ; value` | Property at a level. Comma-separated costs stay in one cell |
| `gem_stats` | `level ; slot ; value ; stat_id` | Stat at a level or at `static` |
| `gem_quality_stats` | `quality_type ; slot ; value ; stat_id` | Numeric quality stat, even without translated text |
| `gem_level_text` | `level ; text` | Full translation, including subsequent semicolons and `<br>` spacing |

Slots start at 1 in each group and must be consecutive. Keep stat IDs unique
within a group. Reader errors count nonblank rows after the header.
`gem_level_count` includes internal levels, even those with no rows. Keep this
count on leveled gems: it distinguishes the flat tables from legacy format-1
articles with wide level columns. Existing format-3 tables remain readable.
`gem_min_level` sets the first playable level shown by Item and the lower
bound of saved Skill ranges. Keep lower levels in the data: they still
appear in the progression table.
For a fixed-level gem, use `gem_level_count = 1` and `gem_fixed_level` with
its actual level.
For example, Cast on Death uses level 14 in all its rows. Leave gaps in
unverified client data for review.
Compare the translated text and numeric stats against the same build.

## Verify the readers

Use `pypoe site export --live --output-dir site` and test the Item and Skill modules
together in a sandbox with the matching stylesheet. Compare active, support,
meta and multi-effect cards on narrow screens, in lists and in hover previews.
Check legacy articles too. Deploy the readers before converting articles.
Roll back converted articles before reverting the readers.

For a progression column backed by one stored numeric stat, use
`c1_stat_id` in place of `c1_pattern_extract`. Check the units and values in
Cargo for the saved revision. A preview may still query the last saved rows.
Missing values stay unavailable, zero and negative values are valid, and
duplicate entries for a level are errors. Keep text patterns for ranges,
composite descriptions and stats missing from the index.
