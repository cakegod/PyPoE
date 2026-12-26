# Family 2 report — item, passive and skill hoverbox table rules

Scope: the hoverbox and column/row layout rules in the top-level article
table block, lines 2018–2192 of the attached `Timeless.css` (ranked entries
2033–2193; ranked line numbers are a few lines off from the attached file, so
this report uses the actual attached-file line numbers).

Files in this directory:

- `Timeless.css` — full copy with family 2 edits only
- `timeless.patch` — unified diff against `src/Timeless.css`
- `templates.md` — exact module edits needed for the three new hook classes
- `verification.txt` — PostCSS flatten/parse check and specificity table
- `flattened-analysis.txt` — earlier flattened selector dump (debug only)

## A. Scope and coverage counts

- Rule nodes in lines 2018–2192: **36**. Six of these are generic top-level
  table-list wrappers (`table:is( .wikitable, ... )...` at lines 2097, 2100,
  2103, 2111, 2139, 2152) and are owned by family 3; they are not edited here.
- Family 2 selector occurrences examined: **30** (rules and nested sub-rules,
  including simple ones).
- Rule nodes changed: **5** (2018, 2034, 2039, 2158, 2169).
  The 2034 rule is merged into the 2018 rule, so the result is 4 rules for
  those 5 selectors.
- Complex selectors simplified: **5**.
  - 2018 and 2034: three-class list replaced by one hook class; 2034 selector
    removed by nesting its declaration inside 2018.
  - 2039: three-class list replaced by one hook class.
  - 2158: two-class list replaced by one hook class.
  - 2169: two `:has()` conditions replaced by one table hook class.
- Rules left unchanged: 25 family selector occurrences. The complex ones left
  unchanged are listed in section B.4 with reasons.
- No declaration was added, removed, or changed. PostCSS + postcss-nesting
  flattening gives 530 rules with declarations and 1,184 declaration items in
  both files; the at-rule + declaration-block multiset is identical.

## B. Changed selectors, matched DOM, replacement, emitters

Notation: `LARGE3` = `:is( .c-passive-hoverbox--large, .c-item-hoverbox--large, .c-skill-hoverbox--large )`,
`LARGE2` = `:is( .c-passive-hoverbox--large, .c-item-hoverbox--large )`.
`W` below is the outer family-3 wrapper:
`#mw-content .mw-parser-output table:is( .wikitable, .cargoTable, .mw-datatable, .item-table, .guide-table, .quest-table, .responsive-table ):not( table table )`.

### B.1 Line 2018 rule (and line 2034 merged into it)

Current selector (line 2018, inside `@media screen`):

```css
&:has( > tbody > tr > td:first-child > :is( .c-passive-hoverbox--large, .c-item-hoverbox--large, .c-skill-hoverbox--large ) )
```

Current selector (line 2034, inside `@media ( width < 1100px )`):

```css
&:has( > tbody > tr > td:first-child > :is( .c-passive-hoverbox--large, .c-item-hoverbox--large, .c-skill-hoverbox--large ) ) > :is( thead, tbody ) > tr > :first-child
```

DOM and intent: matches a top-level article table (one of the table types in
`W`) that has a `tbody` row whose first cell is a `td` with a direct child
that is a large item, passive, or skill hoverbox. For that table:

- `width: 100%` below 1100px;
- `width: 100%` if the table is `.quest-table`, `.navbox`, or `.navbox-inner`;
- first-column `th`/`td` in `thead`/`tbody` rows get `text-align: left` and
  `vertical-align: middle`;
- below 1100px, the first-column cells get `width: clamp( 9rem, 19%, 20rem )`.

The hoverbox root is the `<span class="hoverbox c-…-hoverbox c-…-hoverbox--large">`
built by `Module:Item link`, `Module:Passive skill link`, or `Module:Skill link`.
The table's first cell contains that span as a direct child (item table:
`tr:tag('td'):wikitext(h.item_link(...))`; passive/skill tables use the same
link modules in their name column).

Replacement:

```css
&:has( > tbody > tr > td:first-child > .p2w-hoverbox-large ) {
	@media ( width < 1100px ) {
		width: 100%;

		> :is( thead, tbody ) > tr > :first-child {
			width: clamp( 9rem, 19%, 20rem );
		}
	}

	&:is( .quest-table, .navbox, .navbox-inner ) {
		width: 100%;
	}

	> :is( thead, tbody ) > tr > :first-child {
		text-align: left;
		vertical-align: middle;
	}
}
```

Hook: `p2w-hoverbox-large` on the same hoverbox root element, emitted when
`args.large` / `tpl_args.large` is true in `Module:Item link`,
`Module:Passive skill link`, and `Module:Skill link` (exact edits in
`templates.md`). No data attribute is needed.

### B.2 Line 2039 rule

Current selector:

```css
> tbody > tr > td > :is( .c-passive-hoverbox--large, .c-item-hoverbox--large, .c-skill-hoverbox--large ) > .hoverbox__activator
```

DOM and intent: inside a top-level article table, matches the
`.hoverbox__activator` that is a direct child of a large item/passive/skill
hoverbox in a body cell. Makes the activator a flex row with reversed order,
gap 8px, left alignment; below 740px a column-reverse stack with smaller gap;
also sets child span/passive-icon-container/img sizing.

Replacement:

```css
> tbody > tr > td > .p2w-hoverbox-large > .hoverbox__activator
```

Hook: same `p2w-hoverbox-large` class on the hoverbox root (section B.1).

### B.3 Line 2158 rule

Current selector (inside `@media screen and ( max-width: 740px )`):

```css
&:has( > tbody > tr > td:first-child > :is( .c-passive-hoverbox--large, .c-item-hoverbox--large ) ) > :is( thead, tbody ) > tr > :first-child
```

DOM and intent: matches a top-level article table that has a `tbody` row whose
first cell directly contains a large passive or large item hoverbox (skill
hoverboxes are excluded). Sets first-column width to `25%` on phones. It
overrides the 19% clamp from line 2034 for item/passive tables; the broken
media rule at line 2162 (`width: 40%`) has higher specificity and comes later,
so it still wins when its condition matches.

Replacement:

```css
&:has( > tbody > tr > td:first-child > .p2w-hoverbox-large-ip ) > :is( thead, tbody ) > tr > :first-child
```

Hook: `p2w-hoverbox-large-ip` on large item and large passive hoverbox roots
only. `Module:Item link` and `Module:Passive skill link` add it together with
`p2w-hoverbox-large`; `Module:Skill link` adds only `p2w-hoverbox-large`.

### B.4 Line 2169 sticky-first-column rule

Current selector (inside `@media screen and ( max-width: 740px )`):

```css
&.item-table:has( > tbody > tr > td:first-child > .c-item-hoverbox--large ):not( :has( > :is( thead, tbody, tfoot ) > tr > :is( td, th ):is( [ rowspan ], [ colspan ] ) ) )
```

DOM and intent: matches a top-level `.item-table` table when:

1. at least one `tbody > tr` has a first-child `td` whose direct child has
   `c-item-hoverbox--large` (a large item hoverbox), and
2. no `tr` in `thead`, `tbody`, or `tfoot` has a child `td` or `th` that has
   `rowspan` or `colspan`.

For such a table, on phones: first-column cells in `thead`/`tbody` rows become
`position: sticky; inset-inline-start: 0; z-index: 2`; first-column body cells
get the base/even/hover background (surface / raised / hover) so the sticky
column covers scrolled content.

Replacement:

```css
&.item-table.p2w-sticky-first
```

Hook: `p2w-sticky-first` class on the `<table>` built by `Module:Item table`,
emitted only when `args.large` is truthy, `#results > 0`, and no generated
header/data cell has `colspan` or `rowspan` (exact conditional edit in
`templates.md`; the module adds `colspan` to some header `th`, e.g. atlas
tier columns use `colspan = 5`).

#### Why the hook condition equals the old selector for `Module:Item table`

- `.item-table` is always emitted by `Module:Item table` (`tbl:attr('class', 'wikitable sortable item-table')`).
- For every result row, the first cell is
  `tr:tag('td'):wikitext(h.item_link(il_args))`. The module passes
  `il_args.large = args.large`. With a truthy `large`, `Module:Item link`
  adds `c-item-hoverbox--large` to the hoverbox container. With
  `#results > 0`, at least one such row exists.
- The browser inserts a `tbody` around `<tr>` children of `<table>`; the
  leading header row and body rows are therefore in a `tbody` in the CSS DOM,
  so `> tbody > tr` sees them. (HTML5 parsing does this for every
  `<table><tr>`; the old selector already relies on it.)
- No generated cell has `rowspan` in the indexed source; header cells get
  `colspan` when `row_info.colspan` is set. The module check must be extended
  if any display helper or other code path sets `colspan`/`rowspan`.

#### Cases where the hook can differ (listed, not hidden)

1. **Non-module `.item-table` tables.** Any wikitext table written as
   `class="wikitable item-table"` by hand, or emitted by another template or
   module, does not go through `Module:Item table` and would lack
   `p2w-sticky-first`. The old selector matched it if the hoverbox/no-span
   conditions held. Check every emitter of `item-table` on the wiki before
   removing the old selector; if manual tables exist, keep the old selector
   for them or add the hook to their producer.
2. **Cached HTML rendered before the module edit.** Old cached pages lack
   `p2w-sticky-first`; deploy modules first and let the job queue re-render or
   purge affected pages before the CSS change. During the transition the old
   selector must stay live.
3. **Error paths in `Module:Item link`.** If a result row can produce an error
   message instead of a hoverbox while `args.large` is truthy, the hook
   condition would be true while the old `:has` condition is false. Check the
   error paths in `Module:Item link` and track actual hoverbox output in
   `Module:Item table` if needed.
4. **Client-side DOM changes.** If a script later adds or removes
   `rowspan`/`colspan` or the large hoverbox after parsing, the old `:has`
   selector would react and the server-side class would not. No such script is
   known; verify gadgets (e.g. sortable-table enhancements do not add spans in
   standard MediaWiki).

#### Specificity drop for the sticky rule

The other four changed selectors keep exact specificity. The sticky selector
drops from `(1,7,11)` to `(1,5,5)` (IDs, classes, elements): the old
`:has(...)` contributed `(0,2,3)` and `:not(:has(...))` contributed `(0,1,3)`.
It remains an ID-level selector (it still contains `#mw-content` plus
`.mw-parser-output`, `.item-table`, `.p2w-sticky-first` and table/`thead`
elements). Every competing declaration on those first-column cells inside
`Timeless.css` (`.wikitable` zebra rules, `.mw-datatable` rules, table hover
and focus rules) has specificity far below `(1,5,5)`, so the result inside
this file is unchanged. Risk: an unknown rule in `MediaWiki:Common.css` or a
gadget with specificity between `(1,5,5)` and `(1,7,11)` targeting those cells
with the same properties (background-color, position, inset-inline-start,
z-index) could now win. That file could not be read from the cloud; check it
before deploying. If such a conflict exists, keep the old selector for the
sticky rule or raise specificity without changing matches.

### B.5 Complex family-2 rules intentionally left unchanged

| Line | Selector (shortened) | Reason left unchanged |
| --- | --- | --- |
| 2080 | `> tbody > tr > td > .hoverbox > .hoverbox__activator:has( > :is( span, .passive-icon-container ) .mw-broken-media )` | `.mw-broken-media` is generated by MediaWiki's parser when a file is missing; templates can be stale or image HTML comes from Cargo fields (`items.html`, `passive_skills.html`). No reliable server-side equivalent. |
| 2113 | `> td.-mod[ data-sort-value ]:not( [ data-sort-value*=' ' ], :has( * ) )` | Cell content can include arbitrary wikitext/HTML from Cargo fields; module cannot know "no element children" without parsing rendered output. |
| 2117 | `> td:first-child > .c-item-hoverbox:not( .c-item-hoverbox--large ) > .hoverbox__activator` | Already short; a small-hoverbox hook would save only the single `:not()` and need a fourth template class. |
| 2123 | `&:has( > tbody > tr > td > .passive-line )` | `.passive-line` is emitted by `Module:Passive skill` (`h.stat_page_links`) as a string inside cells; the enclosing table producer is not identified. Need to check callers of `stat_page_links` and the table that includes it before adding a table hook. |
| 2129–2130 | `&.responsive-table:has( > tbody > tr > td:first-child[ align='center' ] + td:last-child > ul )` (the sibling `&.wiki-table--versions` selector is simple) | Pattern likely comes from hand-authored tables or an unidentified template; no emitter page known for `.wiki-table--versions` or this `.responsive-table` pattern. Find every producer first. |
| 2140–2141 | `> th:has( > .tooltip img )` (the sibling `> th[ data-sort-type='number' ]` selector is simple) | A tooltip template cannot mark its parent `th` without controlling the whole header cell. Needs the table producer to detect tooltip content. |
| 2145 | `> td.-mod:last-child:has( > .c-skill-hoverbox, > strong.error )` | Needs the cell/table producer to know both skill-hoverbox and error content; not proven from indexed source. |
| 2162 | `&:has( > tbody > tr > td:first-child .passive-icon-container .mw-broken-media )` | Same parser-generated broken-media problem as line 2080. |
| 2189 | `> tbody > tr > :is( td.-mod[ data-sort-value*=' ' ], td.-help )` | Already compact; no shorter exact selector found. |

Simple unchanged rules in the block (16): lines 2023, 2027, 2053, 2058,
2064, 2072, 2083, 2112 (item-table row scope helper for 2113/2117), 2124,
2131, 2154, 2163, 2170, 2176, 2180, 2184.

## C. Zero-regression correctness argument

### C.1 Hook classes on the hoverbox root (2018, 2034, 2039, 2158)

For each changed selector the ancestor chain and combinators are unchanged;
only the inner class list `:is( .c-…--large, … )` is replaced by one class on
the **same element**.

- `p2w-hoverbox-large` holds on element E iff E has
  `c-item-hoverbox--large` (via `Module:Item link`), or
  `c-passive-hoverbox--large` (via `Module:Passive skill link`), or
  `c-skill-hoverbox--large` (via `Module:Skill link`). Under the coverage
  check in section D (no other emitter adds those old classes or the hook
  class), E matches the new selector iff E matched the old `:is(...)`, for
  every DOM tree. This does not depend on the hoverbox's internal DOM.
- `p2w-hoverbox-large-ip` holds on E iff E has
  `c-item-hoverbox--large` or `c-passive-hoverbox--large`; the skill module
  does not add it. Same set-equality argument for line 2158.
- Specificity: `:is(.a, .b, .c)` has the specificity of its most specific
  argument, one class `(0,1,0)`, equal to a single class selector `(0,1,0)`.
  Measured resolved selector specificities:
  - 2018/2034 table condition: `(1,4,6)` → `(1,4,6)`
  - 2034 first-column clamp: `(1,5,8)` → `(1,5,8)`
  - 2039 activator: `(1,4,6)` → `(1,4,6)`
  - 2158 25% first column: `(1,5,8)` → `(1,5,8)`
- Cascade order: no rule is reordered except the moved clamp rule below.
  Source order of every other rule is unchanged, so equal specificity keeps
  the same winner.

### C.2 Merging the 2034 clamp rule into the 2018 rule

- Old flattened rule from 2034:
  `W:has( > tbody > tr > td:first-child > LARGE3 ) > :is( thead, tbody ) > tr > :first-child { width: clamp( 9rem, 19%, 20rem ); }`
  inside `@media screen` and `@media ( width < 1100px )`.
- New flattened rule: identical resolved selector (with the hook class) and
  identical declaration, inside the same two media conditions; it is emitted
  from inside the 2018 rule's nested `@media ( width < 1100px )` block.
- Order change: the clamp rule moves earlier by a few lines (before the
  `&:is( .quest-table, .navbox, .navbox-inner )` width rule and the
  first-column text-align rule). It crosses no rule that sets `width` on the
  same first-column cells:
  - the crossed rules set `width` on the **table** (different element) or
    `text-align`/`vertical-align` (different property);
  - later competing first-column width rules at ≤740px (2158 `25%`, 2162
    `40%`) are still after it and keep their original relative order and
    specificity; 2162 still wins when its condition matches.
- Specificity is unchanged `(1,5,8)`, and the 2034 selector is removed only
  because its declaration is now nested under the 2018 rule.

### C.3 Sticky hook (2169)

- For Module:Item table output, the hook condition is a server-side
  computation of the same two `:has` predicates (large item hoverbox in first
  column; no rowspan/colspan in any section row). Under the conditions in
  section B.4, the matched table set is identical.
- Differing cases and specificity are listed in B.4; this is the one change in
  this family that is conditional on wiki-side coverage and on
  `MediaWiki:Common.css`/gadget checks. Keep the old selector until those are
  confirmed.
- All nested selectors under the sticky rule (`> :is(thead,tbody) > tr >
  :first-child`, `> tbody > tr > td:first-child`, even-row, hover/focus-within)
  and all their declarations are unchanged; only the parent table condition
  changes.

### C.4 Parsing and declaration preservation

`node parser/check.cjs src/Timeless.css work/family-2/Timeless.css`:
both files parse with PostCSS + postcss-nesting, zero warnings.
`node parser/verify-family2.cjs`:
530 flattened rules with declarations in both files; 1,184 declaration items
in both; the multiset of `(at-rule context, declaration block)` is identical.
Every changed rule retains its exact declaration list.

## D. Unverified items (wiki pages/modules to check)

1. **All emitters of `c-item-hoverbox--large`, `c-passive-hoverbox--large`, `c-skill-hoverbox--large`** (templates, modules, pages, JS/CSS gadgets). Indexed web results show `Module:Item link`, `Module:Passive skill link`, and `Module:Skill link` as the producers, but the pages themselves were not fetched (bot challenge). Search `insource:"c-item-hoverbox--large"`, `insource:"c-passive-hoverbox--large"`, `insource:"c-skill-hoverbox--large"`. Also check `Module:Item link/sandbox`, `Module:Passive skill link/sandbox`, `Module:Skill link/sandbox` are not the live source.
2. **`Module:Item link` current source** around lines 142–147 (large branch) and its error-return paths.
3. **`Module:Passive skill link` current source** around lines 255–260.
4. **`Module:Skill link` current source** around lines 334–339.
5. **`Module:Item table` current source** around lines 2102–2126 and the end of
   the table build. Check:
   - every use of `colspan` and `rowspan` in the table (header
     `row_info.colspan` exists; display helpers might add more);
   - whether `results` can be empty and how the table is returned;
   - whether any table has `.item-table` without going through this module.
6. **All emitters of `item-table`**: search `insource:"item-table"` across
   templates, modules, and content pages. Any manual `class="item-table"`
   would not receive `p2w-sticky-first`.
7. **`Module:Passive skill`** (`h.stat_page_links` / `.passive-line` callers)
   and **`Module:Passive skill table`** / **`Template:Passive skill table`**:
   needed only to judge the unchanged `.passive-line` rule and confirm the
   large first-column hoverboxes come from `Module:Passive skill link`.
8. **`.wiki-table--versions` and `.responsive-table` with
   `td[align='center'] + td:last-child > ul`**: find the producer pages
   (search `insource:"wiki-table--versions"` and
   `insource:"responsive-table"`); both selectors are unchanged in this diff.
9. **`MediaWiki:Common.css`, `MediaWiki:Common.js`, `MediaWiki:Timeless.js`,
   and gadget definitions**:
   - check that no class starts with `p2w-` (no collision with the three new
     hooks);
   - check for rules matching first-column table cells with specificity
     between `(1,5,5)` and `(1,7,11)` or `!important` on
     `position`/`inset-inline-start`/`z-index`/`background-color` (sticky
     hook specificity drop).
10. **Cached page HTML / job queue**: confirm pages using large item/passive/
    skill hoverboxes and item tables are re-rendered after the module edits
    before the CSS switch.
11. **HTML/DOM assumption**: native HTML parsing inserts `tbody` for `<tr>`
    children of `<table>`. The old sticky selector depends on this; the hook
    does not, but if the DOM lacks `tbody` (non-browser consumer) the old
    selector would not match while the hook class could be present. In real
    browsers this cannot happen. State this assumption in the migration note.
