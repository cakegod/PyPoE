# Family 4 report — form controls and focus states

## A. Scope and coverage counts

**Scope.** All rules whose subject is a form control or a form-control state:
`input`, `select`, `textarea`, `button`, `checkbox`, `radio`, OOUI
`.oo-ui-inputWidget-input` / `.oo-ui-buttonElement-button`, `:disabled`,
`:checked`, `:indeterminate`, `::placeholder`, and the `:focus` /
`:focus-visible` rules attached to those controls. This covers the rule ranked
as line 2792 (our line 2794) and the form-control selector list ranked as line
3262 (our line 3264), plus non-ranked form-control rules in sections 04, 12,
15, 16 and 17.

**Boundary with Family 6.** RCFilters containers/states (including the
`.oo-ui-inputWidget-input` and `.oo-ui-buttonElement-button` rules at lines
2921, 2965–2966, 3020–3021, 3032–3057), WikiEditor toolbar/dialog theme and
layout rules, edit-form labels/links, and the row-level `:focus-visible` table
rule at line 2252 are left to Family 6. The RCFilters checkbox widget
(`.oo-ui-checkboxInputWidget [type='checkbox']`, lines 2942–2957) is in this
family and was examined. Non-form-control focus rules (links, headings,
navigation, table rows) are out of scope.

**Counts (original file line numbers):**

- 52 rule blocks examined: 45 declaration-bearing rules plus 7 selector-only
  nesting parents.
- 70 comma-separated selector entries in the declaration-bearing rules, plus
  7 grouping selectors (77 selector entries including grouping parents).
- 2 rules changed; **5 selector entries simplified** by factoring repeated
  ancestor prefixes into native nesting.
- 0 declarations changed; 0 rules added or removed after nesting flattening;
  0 new classes or attributes proposed.
- Ranked selectors in this family: ranked line 2792 (our 2794) — **changed**;
  ranked line 3262 (our 3264) — examined, kept (see rejected candidates);
  ranked lines 3160/3166 (edit-form checkbox states) — examined, kept.
- Non-ranked selectors beyond the top 60 that were examined include lines
  451, 608–609, 2295–2317, 2337–2367, 2814–2860, 2942–2957, 3118–3140,
  3147–3172, 3175–3203, 3213, 3283, 3304 and 3325–3337.

## B. Changed rules and replacements

### B1. Search-form focus rule — original lines 2360–2365, new lines 2360–2368

**Current selectors:**

```css
#mw-content-text .mw-search-form-wrapper .oo-ui-textInputWidget .oo-ui-inputWidget-input:focus,
#mw-content-text div.drilldown-filters-wrapper .oo-ui-textInputWidget .oo-ui-inputWidget-input:focus,
#mw-content-text .mw-search-form-wrapper .oo-ui-buttonElement-button:focus {
	border-color: var( --wiki-link );
	box-shadow: 0 0 0 1px var( --wiki-link );
	outline: 0;
}
```

**DOM matched / intended match.** Inside `#mw-content-text` (article/search
result area): (1) an OOUI text input (`.oo-ui-inputWidget-input` inside
`.oo-ui-textInputWidget`) inside `.mw-search-form-wrapper` while focused;
(2) the same input inside `div.drilldown-filters-wrapper` while focused;
(3) an OOUI button (`.oo-ui-buttonElement-button`) inside
`.mw-search-form-wrapper` while focused. It gives the focused control a link
colored border, a 1 px ring and removes the native outline. Assumed OOUI DOM:
the input element carries `.oo-ui-inputWidget-input` and sits below a wrapper
carrying `.oo-ui-textInputWidget`; the button carries
`.oo-ui-buttonElement-button`; the wrapper classes are on an element below
`#mw-content-text`.

**Replacement (CSS-only):**

```css
#mw-content-text {
	.mw-search-form-wrapper .oo-ui-textInputWidget .oo-ui-inputWidget-input:focus,
	div.drilldown-filters-wrapper .oo-ui-textInputWidget .oo-ui-inputWidget-input:focus,
	.mw-search-form-wrapper .oo-ui-buttonElement-button:focus {
		border-color: var( --wiki-link );
		box-shadow: 0 0 0 1px var( --wiki-link );
		outline: 0;
	}
}
```

All three selectors share the single ancestor `#mw-content-text`. Native
nesting with one parent selector resolves to the same three selectors. No
attribute, class, template or module edit is needed.

### B2. Form-control baseline rule — original lines 2794–2803 (ranked line 2792), new lines 2796–2807

**Current selectors:**

```css
.mw-body :is( input:not( [ type='checkbox' ] ):not( [ type='radio' ] ):not( [ type='submit' ] ):not( [ type='button' ] ),
select,
textarea ),
.mw-body .oo-ui-inputWidget-input {
	color: var( --wiki-text );
	background-color: var( --wiki-field );
	border-color: var( --wiki-field-edge );
	border-radius: var( --wiki-radius );
	box-shadow: none;
}
```

**DOM matched / intended match.** Inside `.mw-body`: every `input` element
whose `type` attribute is not `checkbox`, `radio`, `submit` or `button`
(including inputs with no `type`, which HTML treats as text), every `select`,
every `textarea`, and every element with class `.oo-ui-inputWidget-input`
(OOUI text/input widgets). It sets the base text color, field background,
border color, radius and removes the box shadow. The `:is()` specificity is
the maximum of its arguments, so `select` and `textarea` also receive the
input branch specificity `(0,4,1)` inside the compound, not `(0,0,1)`.

**Replacement (CSS-only):**

```css
.mw-body {
	:is( input:not( [ type='checkbox' ] ):not( [ type='radio' ] ):not( [ type='submit' ] ):not( [ type='button' ] ),
	select,
	textarea ),
	.oo-ui-inputWidget-input {
		color: var( --wiki-text );
		background-color: var( --wiki-field );
		border-color: var( --wiki-field-edge );
		border-radius: var( --wiki-radius );
		box-shadow: none;
	}
}
```

Both selectors share the single ancestor `.mw-body`. Native nesting with one
parent selector resolves to the same two selectors. The four chained `:not()`
filters and the `:is()` list are kept unchanged. No attribute, class, template
or module edit is needed.

### B3. Unchanged selectors (kept as short exact forms or kept for zero regressions)

| Original line(s) | Selector(s) | Decision and reason |
| --- | --- | --- |
| 451 | `:focus-visible` | Already minimal; kept. |
| 608–609 | `#searchButton, #mw-searchButton` | ID selectors, already minimal; kept. |
| 2295, 2306, 2310, 2317 | `#searchInput`, `&:hover`, `&:focus`, `:is( #searchButton, #mw-searchButton ):focus` | Already nested/compact; kept. |
| 2337–2338 | `.mw-search-form-wrapper .oo-ui-textInputWidget .oo-ui-inputWidget-input, div.drilldown-filters-wrapper .oo-ui-textInputWidget .oo-ui-inputWidget-input` | Nesting under the parent list becomes `:is(.mw-search-form-wrapper, div.drilldown-filters-wrapper)` and raises the first branch specificity from `(0,3,0)` to `(0,3,1)`; kept. |
| 2345–2347 | `#searchInput::placeholder, #mw-content-text …::placeholder` (3 selectors) | Selectors have different ancestors and specificities `(1,0,1)`, `(1,3,1)`, `(1,3,2)`. No single common parent covers the block; `:is()` raises specificity for lower branches; splitting duplicates declarations. Kept. |
| 2790 | `fieldset` | Minimal; kept. |
| 2805–2806 | `:is( button, input, select, textarea ):disabled, .oo-ui-widget-disabled > .oo-ui-buttonElement-button` | Already short; no common parent; kept. |
| 2814–2841 | `.mw-body .oo-ui-buttonElement-framed` button rules, including hover/active/primary states | Already nested; selector forms are minimal. Moving the primary enabled hover rule under the primary block would reorder a rule across the widget-enabled hover/active rules; rejected to keep source order unchanged. Kept. |
| 2847–2848 | `.mw-body :focus-visible, #searchInput:focus-visible` | Different specificity branches `(0,2,0)` and `(1,1,0)`; combining with `:is()` would raise the `.mw-body` branch to `(1,1,0)`; kept. |
| 2855–2860 | content-table / sort-header / parser-output focus-visible rules | Already nested and compact; kept (Family 6 also has boundary interest in row focus rules). |
| 2942–2957 | `.oo-ui-checkboxInputWidget [ type='checkbox' ]` + span / checked / focus | Already nested and short; kept. |
| 3118–3140 | `#wpSummary`, `#wpTextbox1`, `&::placeholder`, `:is( #wpSummary, #wpTextbox1 ):focus-visible` | Already short ID selectors; kept. |
| 3147–3172 | `.editOptions .oo-ui-checkboxInputWidget` checkbox states | Already nested. The focus variant in line 3163 repeats the checked selector with higher specificity `(0,6,1)` vs `(0,5,1)`; removing it can let OOUI/Common.css focus styles win. Kept. |
| 3175–3203 | `#wpSave`, `#wpPreview`, `#wpDiff` base/hover/focus rules | Already short/nested; kept. |
| 3213 | WikiEditor focus-visible list (4 selectors) | Uses `:is()` compactly; different ancestors prevent nesting without duplicating declarations; kept. |
| 3264–3270 | 6-selector WikiEditor/dialog control rule (ranked line 3262) | Chained `:not()` cannot be folded without losing specificity (`(0,3,1)` → `(0,2,1)` for the input branch). Selectors do not share one ancestor; splitting duplicates the 6-declaration block. Kept. |
| 3283 | `.action-edit .oo-ui-messageDialog .oo-ui-buttonElement-button:hover` | Already short; kept. |
| 3304 | `.wikiEditor-toolbar-dialog :is( .ui-state-disabled, :disabled )` | Already short; kept. |
| 3325–3331 | `.wikiEditor-toolbar-dialog .oo-ui-radioInputWidget [ type='radio' ]` + span / checked | Already nested and short; kept. |
| 3337–3338 | `.wikiEditor-toolbar-dialog .oo-ui-inputWidget-input::placeholder, .wikiEditor-ui .ace_search_field::placeholder` | Already short; kept. |

**Rejected specificity-sensitive candidates (for the combined plan):**

1. Fold `input:not( [ type='checkbox' ] ):not( [ type='radio' ] ):not( [ type='submit' ] ):not( [ type='button' ] )` to `input:not( [ type='checkbox' ], [ type='radio' ], [ type='submit' ], [ type='button' ] )`: **rejected** because `:not(A):not(B)` has specificity equal to the sum of its arguments (four attribute selectors) while `:not(A, B)` takes only the maximum (one attribute selector). The rule would drop from `(0,5,1)` to `(0,2,1)` and could lose to OOUI or MediaWiki:Common.css rules.
2. Fold `.wikiEditor-toolbar-dialog input:not( [ type='checkbox' ] ):not( [ type='radio' ] )` to `:not( [ type='checkbox' ], [ type='radio' ] )`: **rejected** for the same reason (`(0,3,1)` → `(0,2,1)`).
3. Rewrite `#searchInput, #mw-content-text …` placeholder/focus lists with `:is()` or list-parent nesting: **rejected** because `:is()` gives every branch the maximum specificity (`(1,3,2)`), and list-parent nesting does the same via `:is()`.
4. Remove the redundant `:focus` branch from `.editOptions` checked checkbox rule: **rejected** because it carries higher specificity for the focused checked state; a competing rule in OOUI or Common.css could otherwise win.
5. Add a `p2w-*` class hook to form controls: **not proposed** because these controls are emitted by MediaWiki core, OOUI, WikiEditor and RCFilters, not by wiki templates or Scribunto modules. A hook would need a core/extension or JS change, not a wiki page template edit, and would risk JS-disabled differences.

## C. Zero-regression correctness arguments

### C1. Search-form focus rule (B1)

- **Resolved selector identity.** `#mw-content-text` is a single parent selector, so the nested block flattens to:

  - `#mw-content-text .mw-search-form-wrapper .oo-ui-textInputWidget .oo-ui-inputWidget-input:focus`
  - `#mw-content-text div.drilldown-filters-wrapper .oo-ui-textInputWidget .oo-ui-inputWidget-input:focus`
  - `#mw-content-text .mw-search-form-wrapper .oo-ui-buttonElement-button:focus`

  These are the original three selectors in the same order.
- **Specificity before → after.** `(1,4,0)` → `(1,4,0)`;
  `(1,4,1)` → `(1,4,1)`; `(1,3,0)` → `(1,3,0)`.
- **Set equality.** Same elements, same states, same ancestor conditions.
  The 3 declarations are unchanged and stay in one declaration block at the
  same source position; no other rule moves. Native CSS nesting with one
  parent selector does not add `:is()` specificity. (PostCSS nesting confirms
  identical flattened selectors.)
- **Assumptions.** DOM assumptions are those in B1. Even if an OOUI widget
  contains additional wrappers, the descendant combinators are unchanged, so
  the match set is unchanged.

### C2. Form-control baseline rule (B2)

- **Resolved selector identity.** `.mw-body` is a single parent selector, so
  the nested block flattens to:

  - `.mw-body :is( input:not( [ type='checkbox' ] ):not( [ type='radio' ] ):not( [ type='submit' ] ):not( [ type='button' ] ), select, textarea )`
  - `.mw-body .oo-ui-inputWidget-input`

  These are the original two selectors in the same order.
- **Specificity before → after.** `(0,5,1)` → `(0,5,1)` for the `:is()` branch;
  `(0,2,0)` → `(0,2,0)` for `.oo-ui-inputWidget-input`. The four `:not()`
  arguments were not folded, so the `:is()` maximum remains `(0,4,1)`.
- **Set equality.** Every input type accepted before is accepted now; inputs
  with `type="checkbox"`, `type="radio"`, `type="submit"` or `type="button"`
  are still excluded exactly as before; `select`, `textarea` and
  `.oo-ui-inputWidget-input` are still matched exactly as before. The 5
  declarations are unchanged at the same source position; no other rule moves.
- **Assumptions.** HTML `input` type attribute matching behaves as in the
  original selector (same attribute selectors are kept verbatim); no DOM
  assumptions beyond the `.mw-body` ancestor already in the original selector.

### Whole-file cascade check

The flattened stylesheet contains 530 declaration-bearing rules and 1,184
declarations both before and after. The ordered fingerprint (at-rule context +
canonicalized selector list + declaration list) has zero differences at every
rule position (`orderedDiff=0`). No rule was lost, added, reordered or changed
in its declarations.

## D. Unverified items (live checks; none block applying this patch)

- Live poe2wiki pages could not be fetched (bot challenge). The two changes
  are pure nesting rewrites with identical flattened selectors, specificity,
  declarations and order, so they do not depend on page-specific DOM. The
  assumed OOUI/WikiEditor/Drilldown DOM in B1 and B2 should still be confirmed
  on `Special:Search` (with and without drilldown filters) and an edit page.
- `MediaWiki:Common.css` was not attached/read. It may contain competing form
  control rules; unchanged selectors keep their original specificity and
  declarations, so this does not affect the patch. Check it if anyone later
  attempts the rejected `:not()`-folding or hook options.
- `MediaWiki:Common.js`, `MediaWiki:Timeless.js`, and `MediaWiki:Gadgets-definition`
  were not read; no new classes or attributes were added, so there are no new
  name collisions to check.
- OOUI, WikiEditor and RCFilters source versions on poe2wiki were not
  inspected. Needed if a hook or specificity-changing rewrite is considered
  later: OOUI `TextInputWidget` / `ButtonInputWidget` markup, WikiEditor
  bundled dialog CSS, RCFilters widget markup. These are extension/core code,
  not wiki pages.
- No template or Scribunto module source is needed for this family.

## E. Declaration/rule preservation and parse check

- PostCSS 8.5.35 with `postcss-nesting` 14.0.3 parses `Timeless.css` and the
  edited file without errors.
- Flattened rule check (`work/family-4/verify.mjs`): original and edited both
  have `530` rules with declarations and `1184` declarations; multiset
  comparison and ordered comparison both report equivalence (`equivalent=true`,
  `orderedDiff=0`).
- Diff (`work/family-4/timeless.patch`) has only 2 hunks; it preserves tabs,
  spacing conventions, native nesting style, comments, declarations and
  section order. No rule is lost.
