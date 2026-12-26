# Family 6 — the rest (sortable tables, table children, media/rows, search, edit/WikiEditor, recent changes, remaining `:has()`)

Source: `.cache/goose/timeless-simplify/src/Timeless.css` (attached live file: 3,401 lines, 86,694 chars, 86,700 bytes).
Work copy: `.cache/goose/timeless-simplify/work/family-6/Timeless.css`.
Patch: `timeless.patch` (unified diff, `a/Timeless.css` → `b/Timeless.css`).

## A. Scope and coverage counts

- The file has **585 PostCSS rule nodes** (including declaration-less nesting containers); after flattening native nesting with `postcss-nesting` it has **530 style rules**.
- Families 1–5 cover **127 rule nodes** (F1 13, F2 31, F3 15, F4 52, F5 17; one rule at original line 2139 is shared F2/F3 and counted once). **Family 6 covers the remaining 458 rule nodes**; I classified all 585 rule nodes and left F1–F5 rules untouched.
- `:has(` occurs 27 times in the file. 16 are in F1/F2/F3/F5 rules; **11 are in family 6** (original lines 245, 704, 1132, 1371, 1552, 2213, 2214, 2244, 2252, 2257, 3209). All 11 are handled in section B/D (1 rewritten, 10 kept with reasons).
- Complexity screen beyond the top 60 (selectors > 120 chars, ≥ 3 combinators, or `:has`/`:not`/`:is` density): 64 rule nodes flagged, **38 in family 6**. All 38 were reviewed; all are either already minimal / specificity-bound / dynamic, and none outside the top 60 has a shorter exact rewrite that preserves matching and specificity. Five of the 38 are also among the changed rules below.
- **Changed: 6 contiguous edit blocks, 10 source rule nodes (including one declaration-less wrapper), 9 flattened rules.** Selector branches in those flattened rules: **23 → 17** (six fewer branches; three branch pairs merged with `:is()`/`&`, one `:has()` argument simplified, and one four-rule block nested under its repeated single-selector parent which also factors two branch pairs).
- File size: 86,700 → **86,374 bytes**; 3,401 → **3,397 lines** (family-6 patch only; this is before combining with other families).
- **Ranked top-60 entries in family 6: 27.** Simplified: 9 (ranks 23, 24, 25, 33, 34, 36, 47, 56, 57). Kept with reasons: 18.

### The 60 ranked entries, owning family and family-6 handling

Line numbers are the approximate `selectors-ranked.txt` lines; the selector text was matched in the source.

| # | ranked line | owning family | family-6 handling / reason kept |
|---:|---:|---|---|
| 1 | 390 | F1 | — |
| 2 | 2792 | F4 | — |
| 3 | 2166 | F2 | — |
| 4 | 1789 | F5 | — |
| 5 | 2251 | F6 | kept: focus/hover is dynamic; `:has(> td)` is not implied by `:has(:focus-visible)` (a tbody row can contain only `th`, e.g. a row header with a focusable control), and an AND of two `:has()` cannot be folded into one list (one `:has(A, B)` is OR) |
| 6 | 2193 | F6 | kept: `.client-js` and `.jquery-tablesorter` are added by MediaWiki JS at runtime; `:not()` cannot be folded into one `:not(a, b)` without lowering specificity |
| 7 | 2077 | F2 | — |
| 8 | 2156 | F2 | — |
| 9 | 2033 | F2 | — |
| 10 | 1794 | F5 | — |
| 11 | 2256 | F6 | kept: hover variant of #5; same reasons |
| 12 | 2138 | F2/F3 | — |
| 13 | 2182 | F2 | — |
| 14 | 2037 | F2 | — |
| 15 | 243 | F6 | kept: short, page-specific main-page `:has()`; removing `.page-Path_of_Exile_2_Wiki` would change matching on other pages |
| 16 | 2115 | F2 | — |
| 17 | 2112 | F2 | — |
| 18 | 2096 | F3 | — |
| 19 | 2286 | F6 | kept: already simple; see B.7 |
| 20 | 2152 | F2 | — |
| 21 | 3262 | F4 | — |
| 22 | 2178 | F2 | — |
| 23 | 3030 | F6 | **simplified**: R6 nesting + first-two-branch `:is()` factoring |
| 24 | 1914 | F6 | **simplified**: R3 `:is(.wikitable > tr, .wikitable > * > tr):nth-child(even) > td` |
| 25 | 2212 | F6 | **simplified**: R5 `:has(> table:not(.quest-table), > .c-responsive-table)` |
| 26 | 1909 | F6 | kept: two simple branches with different matching; no shorter exact form |
| 27 | 316 | F6 | kept: simple `:is(ul, dd)` selector |
| 28 | 3286 | F6 | kept: 11 branches with different roots/specificities sharing one declaration block; `:is()` factoring would raise lower-specificity branches and nesting under `.wikiEditor-ui-toolbar` cannot cover the `.wikiEditor-ui`/dialog/ace branches without splitting the block; see B.8 |
| 29 | 1011 | F6 | kept: folding the two `:not(.emptyPortlet)` into `:not(a, b)` lowers specificity from (0,2,0) to (0,1,0); sibling combinator is already minimal |
| 30 | 1738 | F6 | kept: branches have different specificities (IDs/classes/elements); a shared `:is()` would raise low-specificity branches |
| 31 | 1782 | F5 | — |
| 32 | 310 | F6 | kept: simple table image rule |
| 33 | 3049 | F6 | **simplified**: R6 nesting + last-two-branch `:is()` factoring |
| 34 | 1888 | F6 | **simplified**: R2 `:is(.wikitable > tr, .wikitable > * > tr) > :is(th, td)` |
| 35 | 3160 | F4 | — |
| 36 | 1924 | F6 | **simplified**: R4 `:is(& > tr, & > * > tr):nth-child(even) > td` |
| 37 | 2127 | F2 | — |
| 38 | 3166 | F4 | — |
| 39 | 2169 | F2 | — |
| 40 | 2162 | F2 | — |
| 41 | 2130 | F2 | — |
| 42 | 2025 | F2 | — |
| 43 | 1962 | F6 | kept: single branch `.wikitable > * > tr > :is(th, td)`; its padding differs from the border rule, so it cannot merge |
| 44 | 1551 | F6 | kept: target/has is dynamic core heading state; expanding `:is(:target, :has(...))` would drop specificity of the `:target` branch; no wiki-editable static hook |
| 45 | 289 | F6 | kept: simple main-page portrait grid; page class is required for matching |
| 46 | 2098 | F3 | — |
| 47 | 3041 | F6 | **simplified**: R6 nesting removes repeated wrapper prefix from both branches |
| 48 | 2931 | F6 | kept: chained `:not` keeps (0,2,0) specificity; folding lowers it |
| 49 | 2187 | F2 | — |
| 50 | 2174 | F2 | — |
| 51 | 2151 | F2/F3 | — |
| 52 | 2123 | F2 | — |
| 53 | 2110 | F2/F3 | — |
| 54 | 1966 | F3 | — |
| 55 | 1929 | F6 | kept: simple nested hover rule in `.mw-datatable`; different declaration context from #36 |
| 56 | 1876 | F6 | **simplified**: R1 `:is(.wikitable > tr, .wikitable > * > tr) > th` |
| 57 | 3023 | F6 | **simplified**: R6 nesting removes repeated wrapper prefix |
| 58 | 2243 | F6 | kept: short `:has(> table.quest-table)`; hook would need the unverified `.content-table` emitter and lower specificity; see D |
| 59 | 2143 | F2 | — |
| 60 | 2957 | F6 | kept: chained `:not(...):not(...)` has (0,3,0) specificity; one `:not(a, b)` would lower it; dynamic OOUI icon markup |

## B. Changes: current selectors, DOM, replacements, proofs

All edits are CSS-only. **No new class or data attribute is emitted by family 6**, so `templates.md` has no required template edits. Formatting uses the file's native nesting, tabs, spaces inside `:is()`/`:has()`, and single-quoted attribute values.

### B.1 `.wikitable` header cells (ranked #56; source ~1878)

Current:
```css
	:is( .mw_metadata, .mw-datatable ) th,
	.wikitable > tr > th,
	.wikitable > * > tr > th,
	table.cargoTable th {
		color: var( --wiki-heading );
		background-color: var( --wiki-surface-hover );
	}
```
Intended DOM: `th` header cells in a `tr` that is a direct child of `.wikitable`, or a `tr` whose parent is any element directly under `.wikitable` (normally `tbody`/`thead`/`tfoot`, but the wildcard means any intermediate element). Nested tables are not excluded here; both old branches include them.

Replacement:
```css
	:is( .mw_metadata, .mw-datatable ) th,
	:is( .wikitable > tr, .wikitable > * > tr ) > th,
	table.cargoTable th {
```
Proof: `:is(A, B) > th` matches exactly the union of `A > th` and `B > th`; the two moved branches are the same two complex selectors. Specificity: old `.wikitable > tr > th` and `.wikitable > * > tr > th` are both (0,1,2); new `:is( .wikitable > tr, .wikitable > * > tr )` has max branch specificity (0,1,1) plus `> th` (0,0,1) = (0,1,2). Same list position (immediately after the `.mw_metadata/.mw-datatable` branch, before `table.cargoTable th`); the other branches and all declarations are untouched.

### B.2 `.wikitable` bordered cells (ranked #34; source ~1890)

Current:
```css
	.wikitable > tr > :is( th, td ),
	.wikitable > * > tr > :is( th, td ),
	.mw_metadata :is( th, td ),
	table.cargoTable :is( th, td ) {
		border: 1px solid var( --wiki-line );
	}
```
Replacement:
```css
	:is( .wikitable > tr, .wikitable > * > tr ) > :is( th, td ),
	.mw_metadata :is( th, td ),
	table.cargoTable :is( th, td ) {
```
Proof: same union argument as B.1; `:is(th, td)` stays on the subject cell. Specificity both old branches (0,1,2), new (0,1,2). Same position; declarations identical.

### B.3 `.wikitable` even-row stripe (ranked #24; source ~1916)

Current:
```css
	.wikitable > tr:nth-child( even ) > td,
	.wikitable > * > tr:nth-child( even ) > td {
		background-color: var( --wiki-surface-raised );
	}
```
Replacement:
```css
	:is( .wikitable > tr, .wikitable > * > tr ):nth-child( even ) > td {
```
Proof: the `:is()` subject is the `tr` in both branches, so the following `:nth-child(even)` applies to the same `tr`, then `> td` is its child. The new selector matches `tr` that is a direct child of `.wikitable` or a child of any element that is a direct child of `.wikitable`, with even index among its siblings, and a `td` child. Exactly the union. Specificity: old (0,2,2) each (`.wikitable` + `tr` + `:nth-child` + `td`), new (0,2,2) (`.wikitable`+`tr` inside `:is()` = (0,1,1), plus `:nth-child` (0,1,0) plus `td` (0,0,1)). Same rule position; note this rule is inside `@media screen` and before the `.mw-datatable` rule, unchanged.

### B.4 `.mw-datatable` even-row stripe inside the nested block (ranked #36; source ~1926)

Current (inside the `.mw-datatable { … }` nested rule, inside `@media screen`):
```css
		> tr:nth-child( even ) > td,
		> * > tr:nth-child( even ) > td {
			background-color: var( --wiki-surface-raised );
		}
```
Replacement:
```css
		:is( & > tr, & > * > tr ):nth-child( even ) > td {
			background-color: var( --wiki-surface-raised );
		}
```
Proof: this is inside a nested rule whose parent is the single selector `.mw-datatable`; the `&` nesting selector represents that parent. Per CSS Nesting, `&` resolves to the parent selector (wrapped in `:is()` when needed); with a single parent selector there is no specificity inflation. `postcss-nesting` flattens this to:
```css
:is(.mw-datatable > tr,.mw-datatable > * > tr):nth-child(even) > td
```
which is the exact union of `.mw-datatable > tr:nth-child(even) > td` and `.mw-datatable > * > tr:nth-child(even) > td`. Specificity old (0,2,2) each; new (0,2,2). The selector contains `&` inside `:is()`, which the CSS Nesting spec permits (`&` is a selector and examples use it inside `:is()`); CSS parsers/browsers already must support nesting to read this file. It sits at the same place in the nested block (between `tr:hover td` and `> tbody > tr:hover > td`), so cascade order relative to those rules is unchanged.

### B.5 `.content-table` scroll wrapper (ranked #25; source ~2213)

Current (inside `@media screen` → `#mw-content .mw-parser-output`):
```css
			.content-table:has( > :is( table:not( .quest-table ), .c-responsive-table ) ),
			.c-responsive-table__scroll:has( > table ) {
				max-inline-size: 100%;
				overflow-x: auto;
				overscroll-behavior-inline: contain;
			}
```
Replacement:
```css
			.content-table:has( > table:not( .quest-table ), > .c-responsive-table ),
			.c-responsive-table__scroll:has( > table ) {
```
Intended DOM: a `.content-table` wrapper that has a direct child table that is not `.quest-table`, or a direct child element with class `.c-responsive-table`; and a `.c-responsive-table__scroll` wrapper with a direct child table. Proof: `> :is(X, Y)` on a relative `:has()` argument selects a direct child matching X or Y; `> X, > Y` in `:has()` selects the same union. Specificity of the `:has()` argument: old `:is(table:not(.quest-table), .c-responsive-table)` = max((0,1,1), (0,1,0)) = (0,1,1); new `:has()` takes the most specific selector in its list = max((0,1,1), (0,1,0)) = (0,1,1); outer selector unchanged. `.c-responsive-table__scroll` branch untouched. Same rule position and declarations. (The selector text shrinks by 6 characters; the inner `:is()` level is removed.)

### B.6 Recent-changes RCFilters filter wrapper block (ranked #57, #23, #47, #33; source ~3025–3056)

Current (inside `#mw-content-text { … }`):
```css
	.mw-rcfilters-ui-filterWrapperWidget .oo-ui-tagItemWidget:is( :hover, :focus, :active ) { … }

	.mw-rcfilters-ui-filterWrapperWidget .oo-ui-tagItemWidget .oo-ui-buttonElement-button:is( :hover, :focus, :active ),
	.mw-rcfilters-ui-filterWrapperWidget .oo-ui-buttonElement-frameless > .oo-ui-buttonElement-button:is( :hover, :focus, :active ),
	.mw-rcfilters-ui-filterWrapperWidget .oo-ui-buttonElement-frameless:is( .oo-ui-buttonElement-active, .oo-ui-buttonElement-pressed, .oo-ui-toggleWidget-on ) > .oo-ui-buttonElement-button { … }

	.mw-rcfilters-ui-filterWrapperWidget .oo-ui-buttonElement-framed {
		> .oo-ui-buttonElement-button:is( :hover, :focus, :active, [ aria-expanded='true' ] ),
		&:is( .oo-ui-buttonElement-active, .oo-ui-buttonElement-pressed, .oo-ui-toggleWidget-on ) > .oo-ui-buttonElement-button { … }
	}

	.mw-rcfilters-ui-filterWrapperWidget :is( .oo-ui-buttonElement-framed, .oo-ui-buttonElement-frameless ) > .oo-ui-buttonElement-button:focus,
	.mw-rcfilters-ui-filterWrapperWidget :is( .oo-ui-buttonElement-framed, .oo-ui-buttonElement-frameless ):is( .oo-ui-buttonElement-active, .oo-ui-buttonElement-pressed ) > .oo-ui-buttonElement-button:focus,
	.mw-rcfilters-ui-filterWrapperWidget .oo-ui-buttonElement-framed.oo-ui-toggleWidget-on > .oo-ui-buttonElement-button:focus { … }
```
Intended DOM: the RCFilters filter bar rendered by MediaWiki's RecentChanges filters (JS/OOUI) inside the page content: tag items and framed/frameless OOUI buttons in `:hover`, `:focus`, `:active`, `[aria-expanded='true']`, active/pressed/toggle-on widget states, plus `:focus` rings. These were already tuned for the RCFilters DOM; no selector semantics change here.

Replacement (full block in `timeless.patch`):
```css
	.mw-rcfilters-ui-filterWrapperWidget {
		.oo-ui-tagItemWidget:is( :hover, :focus, :active ) { … unchanged declarations … }

		:is( .oo-ui-tagItemWidget .oo-ui-buttonElement-button, .oo-ui-buttonElement-frameless > .oo-ui-buttonElement-button ):is( :hover, :focus, :active ),
		.oo-ui-buttonElement-frameless:is( .oo-ui-buttonElement-active, .oo-ui-buttonElement-pressed, .oo-ui-toggleWidget-on ) > .oo-ui-buttonElement-button { … }

		.oo-ui-buttonElement-framed {
			> .oo-ui-buttonElement-button:is( :hover, :focus, :active, [ aria-expanded='true' ] ),
			&:is( .oo-ui-buttonElement-active, .oo-ui-buttonElement-pressed, .oo-ui-toggleWidget-on ) > .oo-ui-buttonElement-button { … }
		}

		:is( .oo-ui-buttonElement-framed, .oo-ui-buttonElement-frameless ) > .oo-ui-buttonElement-button:focus,
		:is( :is( .oo-ui-buttonElement-framed, .oo-ui-buttonElement-frameless ):is( .oo-ui-buttonElement-active, .oo-ui-buttonElement-pressed ), .oo-ui-buttonElement-framed.oo-ui-toggleWidget-on ) > .oo-ui-buttonElement-button:focus { … }
	}
```
Proof of matching:
- **Nesting under `.mw-rcfilters-ui-filterWrapperWidget`:** the parent is a single selector; moving that descendant prefix to a parent rule has no effect on matching or specificity. `postcss-nesting` emits `:is(#mw-content-text .mw-rcfilters-ui-filterWrapperWidget) …` (single parent chains); `:is(A B) C` matches exactly the same elements as `A B C` because both require an ancestor matching `A B` for the subject `C`. No declarations are attached to the new wrapper, so it emits no style rule of its own.
- **Branches 1 and 2 of the button-state rule:** original branch 1 = `… .oo-ui-tagItemWidget .oo-ui-buttonElement-button:is(:hover,:focus,:active)` (button descendant of tag item, in state); branch 2 = `… .oo-ui-buttonElement-frameless > .oo-ui-buttonElement-button:is(:hover,:focus,:active)` (direct button child of frameless widget, in state). New `:is( .oo-ui-tagItemWidget .oo-ui-buttonElement-button, .oo-ui-buttonElement-frameless > .oo-ui-buttonElement-button ):is( :hover, :focus, :active )` matches the union of the two subject-parent structures followed by the same state test on the button. Both old branches had specificity (1,4,0) including the ID parent; new has ID+class for parent chain (1,1,0), `:is()` max branch (0,2,0), state `:is()` (0,1,0) = (1,4,0). Branch 3 is untouched except for the shared nesting. All three branches had equal specificity, so branch order in the selector list is irrelevant.
- **Last two focus branches:** old branch 2 = `… :is( framed, frameless ):is( active, pressed ) > .button:focus`; old branch 3 = `… .framed.toggleWidget-on > .button:focus`. New inner `:is( :is( framed, frameless ):is( active, pressed ), .framed.toggleWidget-on ) > .button:focus` matches the union of those two parent structures and the same `> button:focus` subject; both old branches were (1,5,0), new `:is()` max is 2 classes + `:is` parent prefix + button + focus = (1,5,0). Branch 1 (`:is(framed, frameless) > .button:focus`) stays separate at (1,4,0), exactly as before.
- Rules stay in the same consecutive order inside `#mw-content-text`; no element can match a selector of two consecutive rules with different declarations here; the declaration blocks themselves are unchanged.

### B.7 `random-modifier-stats` first header (ranked #19; source ~2288) — kept, not changed

Current: `.mw-body .random-modifier-stats > tbody > tr:first-child > th { background-color: var(--wiki-field); box-shadow: inset 0 0 0 1px var(--wiki-line); padding: 3px 8px; }`.
DOM intended: the first header cell (the collapse toggle) of the small "random modifier stats" table. Indexed source snippets show `Module:Item/core` creating `mw.html.create('table'):attr('class', 'random-modifier-stats mw-collapsed')` with first row `<tr><th class="mw-customtoggle-31">` and `<hr>` inside the second row's `td`. The selector is already short; using `th.mw-customtoggle-31` would match an unrelated/generated toggle class, have lower specificity, and depend on a hardcoded numeric id; using `.random-modifier-stats th` would lower specificity from (0,3,1) to (0,2,1) and could match future header cells. No safe shortening; no hook needed.

### B.8 Kept sub-areas and reasons (no selector changed)

- **Sortable tables / `.jquery-tablesorter` (source ~2195–2209, ~2258 etc.):** `.client-js .sortable:not( .jquery-tablesorter ) > * > tr:first-child > th:not( .unsortable )` and `.jquery-tablesorter th.headerSort` depend on classes added at runtime by MediaWiki's JS/DOM (`.client-js`, `.jquery-tablesorter`, `.unsortable`, `.headerSort*`). A template hook cannot represent JS-enhanced state; chained `:not()` cannot be folded without changing specificity (`.sortable:not(a):not(b)` vs `:not(a, b)`). Kept.
- **`:focus-visible` / hover row rules (source ~2248, ~2253):** dynamic pseudo-classes; two `:has()` requirements are an AND (child `td` present AND a descendant focus-visible/hover state), and CSS `:has(A, B)` is OR. A header-only tbody row (a `th` with a focusable sort control) is excluded by the original `:has(> td)`; dropping it would change behavior. Kept.
- **Search and autocomplete (section 12):** input/select/textarea/checkbox/button focus and placeholder rules are family 4 (left alone: `#searchInput` ×2, `:is(#searchButton,#mw-searchButton):focus`, search form input/placeholder/focus lists, `#mw-content-text .mw-rcfilters...` placeholder/input focus). Family-6 parts: `.mw-search-form-wrapper :is(.oo-ui-iconElement-icon, .oo-ui-indicatorElement-indicator), div.drilldown-filters-wrapper :is(...)` has two branches with different specificity (0,2,0) and (0,2,1); factoring with `:is(.mw-search-form-wrapper, div.drilldown-filters-wrapper)` would raise the first branch to (0,2,1), so kept; `.suggestions` block is already nested and its `:is()` lists are minimal; remaining rules (`#mw-searchoptions...`, `.mw-search-profile-tabs .current a`, `div.drilldown-filters-wrapper, .oo-ui-popupWidget-popup`, `#searchText .oo-ui-indicator-clear`) are already simple. The `#mw-content-text` focus list is a single rule with all branches already sharing `#mw-content-text`; wrapping a single rule under `#mw-content-text` would add lines and is family-4/shared, so not changed.
- **Edit form / WikiEditor (section 17; family-6 parts):** `.editOptions`, `.action-edit .oo-ui-messageDialog`, `.wikiEditor-ui-toolbar`, `.wikiEditor-ui .wikiEditor-ui-toolbar` and `.wikiEditor-toolbar-dialog` are already nested. The 11-branch `.wikiEditor-ui-toolbar .page-characters ...` rule (ranked #28) shares one declaration block across branches rooted at `.wikiEditor-ui-toolbar`, `.wikiEditor-toolbar-dialog`, `.wikiEditor-ui` with different specificities (2–7 classes); `:is()` factoring would raise lower-specificity branches; splitting the rule to nest only the first six branches would duplicate the declaration block and add a wrapper rule without changing selector matching, so kept. `.wikiEditor-toolbar-dialog:has( > #wikieditor-toolbar-link-dialog )` detects a WikiEditor JS dialog (id generated by the extension); no wiki-editable emitter, selector already short. Form-control lists, `#wpSummary`/`#wpTextbox1`/`#wpSave`/`#wpPreview`/`#wpDiff`, checkbox/radio widget rules and disabled/placeholder input rules in this section are family 4 (left untouched).
- **Recent changes remaining:** all RCFilters layout rules not changed are already grouped under `.mw-rcfilters-ui-overlay` or `.mw-rcfilters-ui-filterWrapperWidget`; `.mw-rcfilters-ui-overlay :is( .oo-ui-menuSelectWidget, ... )` is an already-compact `:is()` list; folding the extra `.mw-rcfilters-ui-itemMenuOptionWidget.oo-ui-flaggedElement-muted` branch into that `:is()` would raise the other branches' specificity from (0,2,0) to (0,3,0), so kept. `&:not( :last-child ):not( .mw-rcfilters-ui-itemMenuOptionWidget-identifier-talk )` has specificity (0,2,0) from the two `:not()`s; one `:not(a, b)` would have (0,1,0), so kept. `.oo-ui-checkboxInputWidget` and input focus/placeholder rules are family 4.
- **All remaining `:has()` in F6:** heading target (ranked #44) is core parser markup/dynamic target and `:is()` expansion lowers the `:target` branch specificity; `#personal:has(#pt-login)`, `#mw-content-block:has(> #mw-related-navigation)`, `#footer-copyrightico:has(img[src=''])` are Timeless-skin markup (not editable through wiki pages; skin PHP change would be needed, and selectors are already short); `.page-Path_of_Exile_2_Wiki .mw-parser-output > p:first-child:has(> br:only-child)` is short and page-specific; `.content-table:has(> table.quest-table)` is short and shares the unverified `.content-table` emitter described in D. None can be replaced by a template hook without a named source change.
- **`.mw-portlet:not(.emptyPortlet) ~ .mw-portlet:not(.emptyPortlet)` (ranked #29)** and `.oo-ui-iconElement-icon:not(...):not(...)` (ranked #60): `:not()` lists take max specificity, so folding chains changes specificity; kept.
- **`.sitedir-ltr` / `.sitedir-rtl` pairs:** the file comment says direction classes must stay outside `:is()` so CSSJanus preserves both choices; kept.
- **Ace/syntax highlighting (section 14):** rules are already compact (mostly flat `.ace-tm` + `.mw-highlight` lists with `:is()`); branches have unequal specificities and are interleaved with other rules, so no safe common nesting; kept.
- **Base table / other `.wikitable` child chains:** `.wikitable > tr > :is(th, td)` (padding, ranked #43), `.wikitable > * > tr > :is(th, td)` (table shells), `.mw-datatable` hover rules, `table.cargoTable` `&.noMerge`/`&.mergeSimilarCells` rules, `.mw-datatable, .mw-body .mw-datatable > ...` are either single branches, different declaration blocks, or inside F3-owned wrappers; kept.
- **Content tables:** `.content-table > table.wikitable:not( table table, .item-table, .skill-progression-table, .guide-table, .quest-table, .cargoTable, .mw-datatable, .responsive-table, .navbox, .mw-collapsible, .sortable )` and `:is( .content-table, .c-responsive-table__scroll ) > table:is( .wikitable, .item-table, .mw-datatable )` are already compact `:not()`/`:is()` lists; removing `.wikitables` etc. would change matching/specificity; `.content-table-wrapper.overflowed` states are already nested (`&::before`, `&.scroll-right...`) and controlled by page/JS state.
- **Everything else:** single-branch simple selectors (`.mw-body .mw-changeslist table.mw-enhanced-rc`, `.mw-plusminus-*`, `.c-cblock`, navbox, footer, notices, code/diff rules) have no repeated structure to factor.

## C. Zero-regression argument (combined for family 6)

- **Parse/flatten check:** both original and modified CSS parse with PostCSS and flatten with `postcss-nesting` (the same nesting semantics the browser applies). Flattened rules: **530 original, 530 modified**.
- **Declarations and order:** comparing every flattened rule in order as `(at-rule context, declaration block)` shows **0 differences**; the set of unique declaration tuples is **identical (529 / 529, no additions or removals)**. All declaration blocks, property order, `!important` flags and values are unchanged. No rule was reordered; R6's new parent has no declarations and emits no rule.
- **Selectors:** exactly 9 flattened rules changed (the 6 edit blocks above). Specificity for every affected branch is unchanged:
  - B.1/B.2/B.3: (0,1,2)/(0,1,2)/(0,2,2) → same.
  - B.4: (0,2,2) → (0,2,2).
  - B.5: rule branches (1,3,1) and (1,2,1) → same (including :has() argument specificity (0,1,1)).
  - B.6: all branches unchanged: tagitem (1,3,0) → (1,3,0); button-state branches (1,4,0) → (1,4,0); framed states (1,4,0) → (1,4,0); focus branches (1,4,0), (1,5,0), (1,5,0) → same.
  These numbers are computed from the flattened output by a selector-specificity script (`analyze.mjs`; `postcss-selector-parser` rules including `:is()/:not()/:has()` max-argument specificity) and stored in `analysis.json`.
- **Matching set proofs:** each replacement is either a De Morgan/`:is()` union of exactly the old branches, or a nesting rewrite under a single-selector parent. No assumption about an optional template class is used; the edits rely only on the CSS selector grammar and the existing DOM relationships (`.wikitable`/`.mw-datatable` tables, `.content-table` wrapper children, OOUI RCFilters elements, `#mw-content-text` scope). DOM helper elements such as browser-inserted `tbody` do not affect the union proofs (the wildcard `*` branch already allowed any intermediate element).
- **Cascade/order:** every changed rule occupies the same position in the flattened rule order as the rule it replaces; selector list order inside a rule cannot affect matching/cascade when branch specificities are equal (B.1–B.4 and B.6 branch pairs all equal); the uncombined branch in B.6 keeps its lower specificity. No competing rule in Timeless.css becomes newly visible/hidden for a matched element because specificity is unchanged and matching is identical.
- **Assumptions:** the live file equals the attached source; browsers implement native CSS nesting, `:is()`, and `:has()` (the file already requires all three, including nested type selectors and `@container` range syntax). B.4 additionally uses `&` inside `:is()`, which is valid per CSS Nesting Level 1 and produces the identical flattened selector under `postcss-nesting`; see D for the live browser check.

## D. Unverified items (live checks; no local commands needed)

- **Live `MediaWiki:Timeless.css` revision** must equal the attached 3,401-line file before applying the patch (the attachment is dated 2026-12-26); no live fetch was possible because poe2wiki's anti-bot challenge blocks the cloud.
- **MediaWiki:Common.css, MediaWiki:Timeless.js, MediaWiki:Common.js and site gadgets:** no access from the attachment; check for any rules that target the same elements with the same properties (all specificity/order was preserved, so risk is low) and for any `p2w-` class names (this family adds none). No new attribute names are introduced by family 6.
- **Target browsers:** no browser was available in the cloud to render the patched file. The file already needs full native nesting (Chrome 120+, Firefox 117+, Safari 17.2+ per caniuse/MDN); B.4's `:is( & > tr, & > * > tr )` should be checked in those browsers (or kept only if the project wants to avoid `&` inside `:is()`; the flattened equivalent is identical). Check on a page with a `.mw-datatable` (zebra rows), a page with a normal `.wikitable`, a page with `.content-table`/`.c-responsive-table`/`.c-responsive-table__scroll` wrappers, and Special:RecentChanges (RCFilters).
- **Template/module sources for optional hooks (not used in this patch):**
  - exact emitter(s) of `.content-table`, `.c-responsive-table`, `.c-responsive-table__scroll`, `.content-table-wrapper.overflowed`: not present in the attached CSS and not verified. Candidate pages to check on the wiki: the template/module producing these wrappers (search insource for `content-table` / `c-responsive-table`; indexed snippets mention `Module:Item table`, `Module:Modifier table`, `Module:Skill`, `Module:Passive skill table`, `Module:Util`, but none was confirmed to emit these wrappers). If a future hook is wanted: add a class such as `p2w-scroll` to the wrapper in that emitter (exact condition: direct child table without `.quest-table`, or direct child `.c-responsive-table`; for `.c-responsive-table__scroll` a direct child table; for the narrow-screen quest rule, add `p2w-scroll-quest` when a direct child `table.quest-table` exists), keep the current selectors until old cached pages are purged, and preserve specificity (current `.content-table:has(...)` has higher specificity than a single class; use `.content-table.p2w-scroll` plus proof or keep the old selector). **Not applied** because the source is unverified and the old selector must remain for cached markup.
  - `Module:Item/core` (`random-modifier-stats` table): indexed web snippets show `mw.html.create('table'):attr('class', 'random-modifier-stats mw-collapsed')` and header `th` with `mw-customtoggle-31`; confirm live before relying on that DOM. No hook/change used (selector already minimal).
  - `Module:Item table` / `Module:Modifier table`: indexed snippets show tables emitting `wikitable sortable item-table` / `wikitable sortable modifier-table` and adding `responsive-table` when `responsive` is set; these are F2/F3 concerns, listed for cross-family verification.
- **Core/skin/extension sources not editable through wiki pages:** Timeless skin markup (`#pt-login` inside `#personal`, `#mw-related-navigation` inside `#mw-content-block`, `#footer-copyrightico` image), MediaWiki core parser/RDFa headings (`mw-headline`, `:target`), sortable-table JS (`.client-js`, `.jquery-tablesorter`, `.headerSort*`), RCFilters/WikiEditor OOUI JS markup. If static hooks are desired for `#personal:has(#pt-login)`, `#mw-content-block:has(> #mw-related-navigation)`, `#footer-copyrightico:has(img[src=''])`, heading target or WikiEditor dialog, they require changes in those skin/extension/core sources (not wiki-editable) and are not part of this patch.
- **Cached parser output:** this family-6 patch is CSS-only, so there is no template/cache migration dependency for it. If combining with other families' template hooks, follow the parent migration order (emit attributes/templates first, keep old selectors during transition, purge caches, then remove legacy selectors).

## E. Parsing and declaration-preservation result

- Command data: PostCSS parse + `postcss-nesting` flatten of `src/Timeless.css` and `work/family-6/Timeless.css` succeeded (no parse errors).
- Flattened style rules: 530 before, 530 after.
- Declaration-block sequence (context + declarations, in order): 0 differences.
- Unique declaration tuples: 529 before, 529 after; 0 missing, 0 added.
- Changed flattened selector rules: 9; all specificity tuples per branch unchanged (verified with `postcss-selector-parser`-based calculation; `analysis.json`).
- Output files: `Timeless.css`, `timeless.patch`, `templates.md`, `report.md`, `analyze.mjs`, `analysis.json`, `original.flat.css`, `modified.flat.css`.
