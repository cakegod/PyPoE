# Family 2 — template and module edits for the hoverbox table hooks

These edits cannot be made from the cloud because poe2wiki blocks automated
requests. They are written as exact conditional edits. Check the current page
source before applying; line numbers below come from the public search index
read on 2026-12-26 and may have shifted.

No template edit is needed for the pure CSS merge in `timeless.patch` (the
`@media ( width < 1100px )` clamp rule moved under the `:has(...)` rule).

## New classes (one scheme: `p2w-*`)

| Class | Put on | Means |
| --- | --- | --- |
| `p2w-hoverbox-large` | the large hoverbox container (`<span class="hoverbox ...">`) | this element has `c-item-hoverbox--large`, `c-passive-hoverbox--large`, or `c-skill-hoverbox--large` |
| `p2w-hoverbox-large-ip` | the large item or large passive hoverbox container | this element has `c-item-hoverbox--large` or `c-passive-hoverbox--large` (never the skill variant) |
| `p2w-sticky-first` | the `<table>` built by `Module:Item table` | the table is `.item-table`, has at least one result row whose first cell has a large item hoverbox, and has no `td`/`th` with `rowspan` or `colspan` in any `thead`/`tbody`/`tfoot` row |

All three names are absent from `Timeless.css`. Verify on the wiki that the
`p2w-` prefix does not occur in `MediaWiki:Common.css`, `MediaWiki:Common.js`,
`MediaWiki:Timeless.js`, or gadgets (see `report.md` section D).

## 1. `Module:Item link` (implements `Template:Item link`)

The indexed source shows (around lines 142–147):

```lua
local container = mw.html.create('span')
container:addClass('hoverbox c-item-hoverbox')

if args.large then
	container:addClass('c-item-hoverbox--large')
end
```

Change the `large` branch to:

```lua
if args.large then
	container:addClass('c-item-hoverbox--large p2w-hoverbox-large p2w-hoverbox-large-ip')
end
```

Resulting large item hoverbox outer HTML:

```html
<span class="hoverbox c-item-hoverbox c-item-hoverbox--large p2w-hoverbox-large p2w-hoverbox-large-ip">
	<span class="hoverbox__activator c-item-hoverbox__activator">...</span>
	<span class="hoverbox__display ...">...</span>
</span>
```

Small item hoverboxes (`args.large` false/nil) get none of the new classes.

## 2. `Module:Passive skill link` (implements `Template:Passive skill link`)

The indexed source shows (around lines 255–260):

```lua
local container = mw.html.create('span')
container:addClass('hoverbox c-passive-hoverbox')

if tpl_args.large then
	container:addClass('c-passive-hoverbox--large')
end
```

Change the `large` branch to:

```lua
if tpl_args.large then
	container:addClass('c-passive-hoverbox--large p2w-hoverbox-large p2w-hoverbox-large-ip')
end
```

## 3. `Module:Skill link` (implements `Template:Skill link`)

The indexed source shows (around lines 334–339):

```lua
local container = mw.html.create('span')
container:addClass('hoverbox c-skill-hoverbox')

if tpl_args.large then
	container:addClass('c-skill-hoverbox--large')
end
```

Change the `large` branch to:

```lua
if tpl_args.large then
	container:addClass('c-skill-hoverbox--large p2w-hoverbox-large')
end
```

Do **not** add `p2w-hoverbox-large-ip` to the skill hoverbox. Rule 2158
(`width: 25%` at `max-width: 740px`) excludes the skill variant.

## 4. `Module:Item table` (implements `Template:Item table`, `Template:Drop enabled item table`, `Template:Drop enabled base item table`, `Template:Drop enabled unique item table`, `Template:Gem table`, `Template:Drop enabled gem table`)

The indexed source shows the table setup (around lines 2102–2106):

```lua
local tbl = mw.html.create('table')
tbl:attr('class', 'wikitable sortable item-table')
if m_util.cast.boolean(args.responsive) then
	tbl:addClass('responsive-table')
end
```

The table header row is added around lines 2109–2124; rows are added in the
`for _, row in ipairs(results) do` loop that starts around line 2127. Row
`row_info.colspan` adds a `colspan` attribute to a header `th` (for example
the atlas tier columns use `colspan = 5`).

After the rows loop ends and before the module returns the table string, add:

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

Before applying, check the whole table-building region for any other place
that sets `rowspan` or `colspan` on a generated `td`/`th` (for example in a
display helper). If one exists, include it in `has_spans`. Also confirm that
`h.item_link(il_args)` always returns a hoverbox with
`c-item-hoverbox--large` for every result row when `args.large` is truthy; if
an error path can return a row without that hoverbox, track whether any
first-cell hoverbox was actually emitted instead of using `#results > 0`.

Resulting conditional class attribute:

```html
<table class="wikitable sortable item-table p2w-sticky-first">
<!-- or ... item-table responsive-table p2w-sticky-first -->
```

The old CSS condition this replaces:

```css
&.item-table:has( > tbody > tr > td:first-child > .c-item-hoverbox--large ):not( :has( > :is( thead, tbody, tfoot ) > tr > :is( td, th ):is( [ rowspan ], [ colspan ] ) ) )
```

matches an `.item-table` table when:

1. a `tbody > tr` has a first-child `td` whose direct child has
   `c-item-hoverbox--large`; and
2. no `thead`/`tbody`/`tfoot` row has a child `td`/`th` with `rowspan` or
   `colspan`.

In `Module:Item table`, condition 1 is exactly "`args.large` is truthy and the
table has at least one result row" (each result row's first `td` receives
`h.item_link(il_args)` with `large = args.large`). Condition 2 is the absence
of `row_info.colspan` and of any other generated `colspan`/`rowspan`. The
browser DOM puts the leading `<tr>` rows into a `tbody`; HTML5 parsing always
does this for `<table><tr>`, so `tbody > tr` matches the generated rows.

## 5. Coverage that must be confirmed on the wiki

The CSS replacements are zero-regression only when every emitter of the old
classes/conditions gets the hook:

- Search the wiki for `insource:"c-item-hoverbox--large"` —
  `Module:Item link` must be the only emitter, and `Template:Item link` must
  call it.
- Search for `insource:"c-passive-hoverbox--large"` —
  `Module:Passive skill link` only.
- Search for `insource:"c-skill-hoverbox--large"` —
  `Module:Skill link` only.
- Search for `insource:"item-table"` — confirm every `.item-table` table is
  built by `Module:Item table` (or list the other emitters and add the same
  `p2w-sticky-first` condition to them). Manual wikitext tables with
  `class="item-table"` would not get the hook and would lose sticky first
  columns.
- Check `Module:Item link`, `Module:Passive skill link`, `Module:Skill link`,
  and `Module:Item table` sandbox versions are not deployed live, and check
  `Module:Passive skill table` / `Module:Passive skill` for raw copies of the
  hoverbox classes (the indexed `Module:Passive skill` only emits
  `.passive-icon-container` and `.passive-line`, not the large hoverbox
  classes, but verify).

## Migration order

1. Apply the four module edits above (plus any extra emitters found by the
   searches). They only add classes, so their rendered output does not change
   while the old Timeless.css is still live.
2. Confirm the new classes appear on pages that use large item/passive/skill
   hoverboxes and item tables, and that no old emitter was missed. Wait for
   MediaWiki's job queue to re-render transcluding pages (or purge them).
3. Deploy the Timeless.css diff from `timeless.patch`. If full emitter
   coverage cannot be confirmed, keep the old selector for the uncovered
   case (for example keep the old sticky selector if manual `.item-table`
   tables exist).
