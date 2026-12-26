# Template and module changes for the Timeless.css selector patch set

Date: 2026-12-26. Wiki pages could not be read or edited from this environment
because poe2wiki's anti-bot challenge returned HTTP 403. The Lua below is
therefore a conditional edit description, not an applied change. Line numbers
come from the public search index snapshot read on 2026-12-26. Match the edit
to the current page source and test in the module sandbox first.

## Summary

| Patch / hook | Wiki-side change needed first | Status |
| --- | --- | --- |
| `patches/01-timeless-css-only.patch` | None | Ready. CSS-only exact rewrites. |
| `patches/02-timeless-hoverbox-hooks.patch` (or `patches/Timeless.css.patch`) | `Module:Item link`, `Module:Passive skill link`, `Module:Skill link`: add `p2w-hoverbox-large`; add `p2w-hoverbox-large-ip` on item and passive only | Staged. Apply the module edits, verify coverage and cache refresh, then apply the CSS patch. |
| `patches/not-ready/infocard-legacy-removal.patch` | Check `Module:Infocard`; no new class is needed if it already emits `info-card--description` | Not ready. Needs live checks below. |
| `patches/not-ready/p2w-sticky-first.patch` | `Module:Item table` must emit `p2w-sticky-first` under the exact condition | Not ready. Needs emitter and specificity checks. |
| `patches/not-ready/p2w-table.patch` | Every top-level table with one of the seven classes must emit `p2w-table` (core parser, Cargo, templates, raw wikitext) | Not ready. Not achievable through wiki pages alone without core/Cargo support and a full audit. |
| Optional `p2w-scroll` / `p2w-scroll-quest` | Emitter of `.content-table` / `.c-responsive-table*` wrappers is unknown | Design only. No patch included. |

No data attributes are proposed. All hooks are class tokens on elements that
already exist. New names use the single prefix `p2w-`. The attached
`Timeless.css` contains no `p2w-` string. MediaWiki core uses `mw-` and OOUI
uses `oo-ui-` prefixes; `p2w-` does not collide with them by convention.

## Required for the hoverbox hook patch

### 1. `Module:Item link`

The indexed source shows this shape around lines 142-147:

```lua
local container = mw.html.create('span')
container:addClass('hoverbox c-item-hoverbox')

if args.large then
	container:addClass('c-item-hoverbox--large')
end
```

Change only the `large` branch:

```lua
if args.large then
	container:addClass('c-item-hoverbox--large p2w-hoverbox-large p2w-hoverbox-large-ip')
end
```

Resulting large item hoverbox root HTML (existing structure is unchanged):

```html
<span class="hoverbox c-item-hoverbox c-item-hoverbox--large p2w-hoverbox-large p2w-hoverbox-large-ip">
	<span class="hoverbox__activator c-item-hoverbox__activator">...</span>
	<span class="hoverbox__display ...">...</span>
</span>
```

Small item hoverboxes (`args.large` false or nil) get neither new class.

### 2. `Module:Passive skill link`

The indexed source shows this shape around lines 255-260:

```lua
local container = mw.html.create('span')
container:addClass('hoverbox c-passive-hoverbox')

if tpl_args.large then
	container:addClass('c-passive-hoverbox--large')
end
```

Change only the `large` branch:

```lua
if tpl_args.large then
	container:addClass('c-passive-hoverbox--large p2w-hoverbox-large p2w-hoverbox-large-ip')
end
```

### 3. `Module:Skill link`

The indexed source shows this shape around lines 334-339:

```lua
local container = mw.html.create('span')
container:addClass('hoverbox c-skill-hoverbox')

if tpl_args.large then
	container:addClass('c-skill-hoverbox--large')
end
```

Change only the `large` branch:

```lua
if tpl_args.large then
	container:addClass('c-skill-hoverbox--large p2w-hoverbox-large')
end
```

Do **not** add `p2w-hoverbox-large-ip` to the skill hoverbox. The phone-width
25% rule excludes the skill variant (`:is(.c-passive-hoverbox--large,
.c-item-hoverbox--large)`), so the item hook class must keep that exclusion.

### Why these three edits are enough for the CSS hook patch

The new CSS uses only two class tests on the hoverbox root, in the same
positions as the old `:is()` lists:

- `&:has( > tbody > tr > td:first-child > .p2w-hoverbox-large )`
- `> tbody > tr > td > .p2w-hoverbox-large > .hoverbox__activator`
- `&:has( > tbody > tr > td:first-child > .p2w-hoverbox-large-ip ) > ...`
  (phone width only)

The class sits on the same element that carried
`c-item-hoverbox--large`, `c-passive-hoverbox--large`, or
`c-skill-hoverbox--large`. Each old list had specificity `(0,1,0)`; each new
class also has specificity `(0,1,0)`. If every emitter of the old classes adds
the hook class, the matched element set, specificity, declarations and cascade
position stay the same.

### Coverage check before the CSS hook patch

The CSS hook patch is zero-regression only when all of these are true:

1. The three live module pages have the edits above (check current source and
   that the `/sandbox` versions are not the live source).
2. Wiki source search finds no other emitter of
   `c-item-hoverbox--large`, `c-passive-hoverbox--large`, or
   `c-skill-hoverbox--large` in templates, modules, user JavaScript or
   gadgets. Searches: `insource:"c-item-hoverbox--large"`,
   `insource:"c-passive-hoverbox--large"`,
   `insource:"c-skill-hoverbox--large"`.
3. `Template:Item link`, `Template:Passive skill link`, and `Template:Skill link`
   call these modules and add no extra hoverbox class logic.
4. Error paths in those modules cannot create a row without the large hoverbox
   while the old selector would have matched or not matched differently. The
   old `:has()` also required a `<tbody>` inserted by HTML parsing around
   table rows; real browsers always insert it for `<table><tr>`.
5. Pages that use large hoverboxes are re-rendered and their HTML contains the
   new class tokens (job queue or normal purge workflow).
6. `MediaWiki:Common.css`, `MediaWiki:Common.js`, `MediaWiki:Timeless.js` and
   gadgets do not define `p2w-` classes and do not add or remove large hoverbox
   classes at run time.

If any point fails, do not apply the hook patch. Keep the old selector list,
or extend the emitter that was missed and repeat the checks.

## Not ready: `p2w-sticky-first` (Module:Item table)

The designed class `p2w-sticky-first` would replace the complex sticky-column
condition:

```css
&.item-table:has( > tbody > tr > td:first-child > .c-item-hoverbox--large ):not( :has( > :is( thead, tbody, tfoot ) > tr > :is( td, th ):is( [ rowspan ], [ colspan ] ) ) )
```

The table is built by `Module:Item table`. Indexed source snippets show:

```lua
local tbl = mw.html.create('table')
tbl:attr('class', 'wikitable sortable item-table')
```

The proposed insertion after the result-row loop and before the table is
returned:

```lua
-- Keep in sync with the .p2w-sticky-first rule in Timeless.css.
local has_spans = false
for _, row_info in ipairs(row_infos) do
	if row_info.colspan then
		has_spans = true
		break
	end
end
if not has_spans and args.large and #results > 0 then
	tbl:addClass('p2w-sticky-first')
end
```

The old CSS condition requires:

1. a `tbody > tr` whose first child is a `td` with a direct child carrying
   `c-item-hoverbox--large`; and
2. no child `td`/`th` of a `thead`/`tbody`/`tfoot` row that has `rowspan` or
   `colspan`.

Before this can be used, check on the wiki:

- `Module:Item table` current source around lines 2102-2126 and the whole table
  builder for every `colspan` / `rowspan` (header `row_info.colspan` exists;
  display helpers may add more).
- All emitters of `.item-table`: `insource:"item-table"` in templates, modules
  and pages. A hand-written `class="item-table"` table would not get the class.
- Error paths in `Module:Item link` / `Module:Item table` that could make
  `args.large` true without a large item hoverbox in a first cell.
- Any script that adds or removes `rowspan`, `colspan` or large hoverbox
  classes after HTML parse.
- `MediaWiki:Common.css`, `MediaWiki:Common.js`, `MediaWiki:Timeless.js` and
  gadgets for rules on first-column cells with specificity between `(1,5,5)`
  and `(1,7,11)`, or `!important` rules on `position`,
  `inset-inline-start`, `z-index`, or `background-color`. The hook selector
  drops specificity from `(1,7,11)` to `(1,5,5)`. Inside `Timeless.css` no
  competing rule changes, but other stylesheets could not be read.

Because of this specificity drop and the missing emitter proof, the combined
`Timeless.css` keeps the old sticky selector. `patches/not-ready/p2w-sticky-first.patch`
is for evaluation only after those checks pass.

## Not ready: remove the legacy infocard selector (reuse existing class)

Family 1 added **no new class**. `Timeless.css` already has the short selector
`.info-card--description > .info-card__card > .info-card__body`, next to the
long legacy selector for cached and legacy markup. The file comment says to
keep the second selector for legacy infocards and cached markup. The proposed
cleanup removes that second selector after checks.

Pages to inspect first:

- `Module:Infocard` (and `Module:Infocard/sandbox`): confirm where it emits
  `info-card--description` on the root `.info-card` element, and whether the
  condition equals the old selector. The old selector matches an
  `.info-card__body` immediately after `.info-card__header` when:
  - `.info-card__header` has a direct empty `.left` followed by `.middle` with
    a direct `.subheading`, plus a direct empty `.right`; and
  - the body has one element child `.block` with both class tokens `tc` and
    `-normal`, or one element child `.block` whose only element child has
    both tokens `tc` and `-normal`.
- `Template:Infocard`, `Template:Infocard/doc`, `Module:Keyword`,
  `Template:Keyword infobox`, `Module:Data_tables`, `Module:Passive_skill`:
  confirm callers add no wrappers, blocks or classes after the module output.
- `Special:WhatLinksHere/Template:Infocard` and rendered keyword infocard
  pages: look for hand-written or cached "legacy" `.info-card` markup without
  `info-card--description`.
- `MediaWiki:Common.css`, `MediaWiki:Common.js`, `MediaWiki:Timeless.js` and
  gadgets: check for competing rules on `.info-card__body` for `text-align`,
  `background-color` or `box-shadow` with specificity between `(0,3,0)` and
  `(0,13,0)`. The old rule has `(0,13,0)`; the short selector has `(0,3,0)`.

Exact DOM conditions and edge cases are in
[`reports/family-1.md`](reports/family-1.md) and
[`reports/family-1-templates.md`](reports/family-1-templates.md). Do not apply
`patches/not-ready/infocard-legacy-removal.patch` until these checks pass.
If `Module:Infocard` does not emit the class, add it only for the exact
rendered condition; branch 2 (the block's only element child has `tc -normal`)
cannot be derived reliably from raw arguments, so keep the legacy selector if
the module cannot decide it.

## Not ready: `p2w-table`

Family 3 consolidated the five long table-list rules into one outer rule that
still uses the original class list. The optional hook
`table.p2w-table:not( table table )` has the same specificity as the current
outer selector `(1,2,3)`, but it requires every matching table to carry the
class:

- `.wikitable` and `.mw-datatable` come from raw wikitext parsed by MediaWiki
  core. No template can add a class to every raw table. This needs a core
  parser/skin change or editing every page.
- `.cargoTable` comes from the Cargo extension output. A template wrapper
  cannot add a class to Cargo's inner `<table>`.
- `.item-table`, `.guide-table`, `.quest-table`, `.responsive-table` come
  from templates or modules that must be found on the wiki; raw wikitext pages
  using those classes also need the class.

Pages to check before considering `patches/not-ready/p2w-table.patch`:
`Special:Version` (MediaWiki and Cargo versions), templates/modules emitting
the four custom table classes (locate them with `insource:` searches), and
`MediaWiki:Common.css` / JS / gadgets for `p2w-` name collisions. See
[`reports/family-3.md`](reports/family-3.md) and
[`reports/family-3-templates.md`](reports/family-3-templates.md).

## Not ready: `p2w-scroll` / `p2w-scroll-quest`

Family 6 simplified the `.content-table:has(...)` selector without a hook.
A future hook needs the unknown emitter of `.content-table`,
`.c-responsive-table`, `.c-responsive-table__scroll` and
`.content-table-wrapper.overflowed`. Candidate pages from indexed snippets are
`Module:Item table`, `Module:Modifier table`, `Module:Skill`,
`Module:Passive skill table`, `Module:Util`, or a `Template:Content table` if
one exists. None is confirmed. The current `:has()` selectors have higher
specificity than a single added class, so a hook also needs a specificity
proof. No patch is included. Details are in
[`reports/family-6-templates.md`](reports/family-6-templates.md).

## Families with no wiki-side changes

- Family 4 (form controls): no template, module or skin change.
- Family 5 (figures and media): no change; those elements come from MediaWiki
  core parser/gallery output.
- Family 6 applied edits: no change; all are exact CSS-only rewrites.
