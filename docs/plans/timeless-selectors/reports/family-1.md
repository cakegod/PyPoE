# Family 1 report — `.info-card` layout selectors

Date: 2026-12-26. Source: `.cache/goose/timeless-simplify/src/Timeless.css` (3401 lines, 86,694 chars).
Work dir: `.cache/goose/timeless-simplify/work/family-1/`.

Files produced:
- `Timeless.css` — copy of the source; no CSS change is safe to apply now (identical bytes to source).
- `timeless.patch` — intentionally empty (`0` bytes): no zero-regression CSS change is available before the template/cache checks below.
- `future-after-cache-purge.patch` — gated cleanup patch (do NOT apply until the conditions in section D are checked).
- `future-Timeless.css` — full file after the gated cleanup (for reference/diff).
- `templates.md` — conditional `Module:Infocard` edit and needed pages.

## A. Scope and coverage counts

All selectors whose subject is an `info-card` class were examined (`rg -n 'info-card' src/Timeless.css` gives lines 331, 336, 346, 361, 380, 385, 392, 393, 1498).

- Owned rules: **12 rules / 13 selectors**, lines 331–397:
  - `.info-card` (331)
  - `.info-card__card` (336)
  - `.info-card__header` (346) with nested `.heading` (349) and `.subheading` (354)
  - `.info-card__body` (361) with nested `.block` (366), `&:first-child` (369), `&:last-child` (373)
  - `@media screen and ( width < 45em )`: `.info-card` (380), `.info-card__card` (385)
  - `@media screen` description rule (392–397), a selector list of **2 selectors**:
    1. `.info-card--description > .info-card__card > .info-card__body` (simple, existing hook)
    2. `.info-card__header:has( > .left:empty + .middle > .subheading ):has( > .right:empty ) + .info-card__body:has( > .block.tc.-normal:only-child, > .block:only-child > .tc.-normal:only-child )` (complex; 3 `:has()`, 8 class-level tokens + 2 `:empty` + 2 `:only-child`; ranked entry at line 390 points to this rule)
- Shared rule examined but not owned: line 1498 `> :is( .info-card, figure, #toc )` (mobile sizing/float; trivial `:is()` shared with figure/TOC; left untouched for the figure family).
- Rules changed now: **0**. Selectors simplified now: **0**.
- Complex selectors beyond the ranked top 60 in this family: **none**. The only other non-simple selector in scope is the shared line 1498 `:is()` (1 selector, examined, unchanged). The 3-`:has()` selector is the sole complex selector in this family and is in the ranked top 60.
- Potential post-migration simplification: **1 rule / 1 selector** (delete the legacy selector from the line 392 rule once its coverage is verified and caches/legacy markup are cleared). The short selector for that rule already exists (`.info-card--description > .info-card__card > .info-card__body`).

## B. Selectors, matched DOM, intended match, and replacement

### B.1 Simple rules (lines 331–385)
The base infocard rules are already short single-class selectors (native nesting for `.heading`, `.subheading`, `.block`, `&:first-child`, `&:last-child`). No complex selector exists here, so no rewrite is needed; touching them would only reformat or alter specificity. They are kept byte-identical.

### B.2 Complex description rule (lines 392–397; ranked line 390)
Current selectors and declarations:

```css
@media screen {
	/* Keep the second selector for legacy infocards and cached markup. */
	.info-card--description > .info-card__card > .info-card__body,
	.info-card__header:has( > .left:empty + .middle > .subheading ):has( > .right:empty ) + .info-card__body:has( > .block.tc.-normal:only-child, > .block:only-child > .tc.-normal:only-child ) {
		text-align: start;
		background-color: var( --wiki-surface );
		box-shadow: inset 0 2px 8px rgba( 0 0 0 / 35% );
	}
}
```

Selector 1 (short hook):
- Matches: an `.info-card__body` that is a direct child of `.info-card__card`, which is a direct child of an element with class `info-card--description`.
- Intended match: the "compact description" variant of an infocard (the root modifier class chosen by the template/module).
- Specificity: **(0,3,0)** (verified with `@csstools/selector-specificity`).

Selector 2 (legacy complex selector):
- Matches an `.info-card__body` E when both hold:
  1. E's immediately preceding sibling is `.info-card__header` H, and H has:
     - a direct child `.left` that is `:empty`, immediately followed by a sibling `.middle` that has a direct child `.subheading`; and
     - a direct child `.right` that is `:empty`.
  2. E has either:
     - exactly one element child and that child is `.block` with both class tokens `tc` and `-normal` (`:only-child` ignores text nodes and comments); or
     - exactly one element child `.block`, and that `.block` has exactly one element child, which has both class tokens `tc` and `-normal`.
- Intended match (inferred from the selector, `Template:Infocard` documentation snippet, and `Module:Keyword` snippet):
  - `Template:Infocard` parameters are `class`, `above`, `heading`, `subheading`, `headerleft`, `headerright`, numbered blocks `1`–`10`, `nclass` classes `1class`–`10class`, and `below`. `Template:Infocard` calls `Module:Infocard`; modules such as `Module:Keyword`, `Module:Data_tables`, and `Module:Passive_skill` call `Module:Infocard` directly.
  - `Module:Keyword`'s `_keyword_infobox` (lines 166–174 in the indexed snippet) sets `header = data.title`, `subheading = i18n.tooltips.tooltip`, `1 = description`, `1class = 'tc -normal'`, then calls `infocard`. This yields "header with a subheading, no header-left/right content, one block whose class list has `tc -normal`" — exactly selector 2 branch 1.
  - Selector 2 branch 2 covers the variant where the single block's only element child carries `tc -normal` (for example a single `{{c|normal|...}}` / `<span class="tc -normal">` inside the block).
  - The header structure assumed by selector 2 is three sibling wrappers `.left`, `.middle`, `.right` (with `.heading` and `.subheading` inside `.middle`), emitted in that order; `.left`/`.right` must be present in the DOM for `:empty` to match. This is inferred from the selector plus the documented `headerleft`/`headerright` parameters; the module source could not be read (HTTP 403).
- Specificity: **(0,13,0)** — `.info-card__header` 1 + `:has(.left:empty + .middle > .subheading)` 4 + `:has(.right:empty)` 2 + `.info-card__body` 1 + `:has(branch1=4, branch2=5)` 5. Verified with `@csstools/selector-specificity`.

Concrete replacement:
- **No new attribute is needed.** The short hook `.info-card--description` already exists in the CSS and is documented by the file comment as the non-legacy selector. Reuse it to avoid duplicate hooks and to keep one existing naming scheme (`info-card--*`); do not add a parallel `p2w-*` class for the same condition.
- Desired final CSS after verification: the single selector `.info-card--description > .info-card__card > .info-card__body` (diff in `future-after-cache-purge.patch`):

```diff
--- a/Timeless.css
+++ b/Timeless.css
@@ -388,9 +388,7 @@
 }
 
 @media screen {
-	/* Keep the second selector for legacy infocards and cached markup. */
-	.info-card--description > .info-card__card > .info-card__body,
-	.info-card__header:has( > .left:empty + .middle > .subheading ):has( > .right:empty ) + .info-card__body:has( > .block.tc.-normal:only-child, > .block:only-child > .tc.-normal:only-child ) {
+	.info-card--description > .info-card__card > .info-card__body {
 		text-align: start;
 		background-color: var( --wiki-surface );
 		box-shadow: inset 0 2px 8px rgba( 0 0 0 / 35% );
```

- Emitter and exact HTML change (conditional; details in `templates.md`): the root element that already carries `info-card` should carry `info-card info-card--description` when, and only when, the rendered DOM satisfies selector 2's conditions and has the standard `.info-card > .info-card__card > .info-card__body` structure. The module to inspect/change is **`Module:Infocard`** (not individual callers): `Template:Infocard` forwards to it and `Module:Keyword` and other modules require it. No header/body element names or tag types are changed.
- `timeless.patch` is empty because applying the replacement now would remove legacy/cached support.

CSS-only alternatives considered and rejected:
1. Merge the two chained header `:has()` calls into one `:has()`: `:has(a, b)` means OR, not AND. Merging via a single chain such as `> .left:empty + .middle:has( > .subheading ) ~ .right:empty` needs nested `:has()` (invalid: Selectors 4 and browser parsing tests forbid `:has()` inside `:has()`/`:is()`/`:where()` inside `:has()`), and also assumes `.right` comes after `.middle` (not stated by the current selector). Without nesting, there is no single relative selector that checks both `.middle`'s child and a sibling `.right`.
2. Fold the two body branches with `:is()`: e.g. `> .block:only-child:is( .tc.-normal, :has( > .tc.-normal:only-child ) )` also needs nested `:has()` (invalid). Splitting into chained `:has()` changes specificity (computed (0,6,0) vs (0,5,0)) and is longer, not simpler.
3. Replace `:has(> .right:empty)` with `:not(:has(> .right:not(:empty)))`: longer and changes behavior when `.right` is absent (the original requires a `.right` element; the negation would match an absent `.right`).
4. Drop any sub-condition (`:empty` checks, `.left`/`.middle` adjacency, subheading, block only-child, `tc`/`-normal`): each guards real variants (header left/right content, multiple blocks, `.block` with non-normal content, non-normal tone); dropping any of them applies the inset/background/text-align to cards that do not get it today.
5. Native nesting/grouping: moving the prefix into a parent rule would resolve to the same selectors and add braces; it does not reduce selector complexity or matching work. Reformatting only adds diff noise.
6. Attribute/data hook: no data attribute is needed while the existing modifier class can carry the state; adding one would duplicate state.

## C. Zero-regression correctness argument

### Current patch (`timeless.patch`, empty)
Selectors, declarations, source order, specificity and formatting are unchanged, so the matched set and computed styles are unchanged on every page, including cached/legacy markup, print media, and edge DOMs. PostCSS parse check passes.

### Future cleanup (`future-after-cache-purge.patch`)
For zero regression, all of the following must hold before removing selector 2:
1. Every element matched by selector 2 has `.info-card--description` on its root `.info-card`, and the element sits at `.info-card--description > .info-card__card > .info-card__body` so selector 1 matches it. Selector 2 alone does not require `.info-card__card` or `.info-card` ancestors; legacy hand-written markup with a different wrapper would be lost. (DOM assumption; check needed.)
2. Every element that gets `.info-card--description` from the module matches selector 2 today. If the module adds the class too broadly, the rule would newly apply to cards that did not get it before. This requires a DOM-equivalent predicate.
3. No competing rule for `text-align`, `background-color` or `box-shadow` sits between specificities (0,3,0) and (0,13,0) on `.info-card__body`. Today, for an element matching both selectors, the declaration carries the higher specificity (0,13,0); after removal it carries (0,3,0). Inside `Timeless.css`, the only other `.info-card__body` rule is the base rule at line 361 with specificity (0,1,0), earlier in source; the declarations are identical in property set, and the description rule still wins. Other stylesheets (Common.css, skin, gadgets) are not available here and cannot be checked (wiki HTTP 403). If a competing rule exists, keep selector 2 or do not apply the cleanup.
4. If all elements matched by selector 2 have the class and the selector-1 structure, removal is set-equivalent. PostCSS parse check passes for the future file and no declarations change.

Exact DOM edge cases for the hook predicate (must be tested against real HTML, not guessed):
- `:empty` on `.left`/`.right`: comments are ignored by browser `:empty`; text nodes (including whitespace, depending on selector whitespace support) are not. A parameter that is non-blank in wikitext but expands to nothing (template returning `''`, comment-only, stripped whitespace) produces an empty DOM wrapper and matches selector 2, while a raw argument check would say non-empty. `Module:Arguments` trims whitespace by default, which may hide whitespace-only inputs.
- `.middle > .subheading`: requires a direct `.subheading` child. `heading` may or may not exist; it must not be required.
- Header wrappers: selector 2 requires the `.left` element to exist (and be immediately followed by `.middle`) and a `.right` element to exist. If `Module:Infocard` omits wrappers when the parameter is empty, selector 2 does not match those cards at all, and the hook must not fire for them; if wrappers are always emitted, empty params yield empty DIVs. Check `Module:Infocard`.
- `:only-child` counts element children only; text/whitespace nodes between blocks do not stop a block or `.tc.-normal` from being the only element child. Multiple nonempty numbered blocks (1–10) disqualify; empty numbered args likely emit no block in the module (to verify).
- The block's class list must contain both tokens `tc` and `-normal` (e.g. `1class = 'tc -normal'`); an element with class `tc-normal` or `-normal` alone does not match. Extra classes on the block are allowed by selector 2 as long as those two are present.
- Branch 2 requires the single block's only element child to have both `tc` and `-normal`. Whether that child exists is a property of the rendered wikitext (for example a single `{{c|normal|...}}` span); a module predicate over raw arguments cannot reliably know it. If the module cannot evaluate the rendered structure, emit the hook only for the module-controlled branch 1 and leave selector 2 for branch 2 (no simplification), rather than risk a regression.
- The root > card > body structure must hold for selector 1; selector 2 itself only requires header + body siblings.

DOM assumptions explicitly stated:
- Template/Module:Infocard render the header as sibling direct children `.left`, `.middle`, `.right` of `.info-card__header` in that order, with `.heading` and `.subheading` direct children of `.middle`; `.info-card__header` and `.info-card__body` are direct children of `.info-card__card`; `.info-card__card` is a direct child of the root `.info-card`. This is inferred from the selector and documented parameters, not from page source (blocked).

## D. Unverified items (need live/read check on the wiki; nothing for Fábio to run)

1. **`Module:Infocard`** — raw source fetch returned HTTP 403 (`?action=raw` and `api.php`). Check:
   - whether/where it adds `info-card--description` to the root `.info-card` element (comment suggests it already does for non-legacy rendering);
   - the exact header/body markup, wrapper presence/order, and block rendering/`nclass` handling;
   - whether the class condition is equivalent to selector 2, including the `:empty`/`:only-child` edge cases above.
   `Module:Infocard/sandbox` should be used to test any change.
2. **`Template:Infocard`** and **`Template:Infocard/doc`** — raw fetch HTTP 403; only search-result snippets were available. Confirm the template still only forwards parameters to `Module:Infocard` (no extra wrapper markup) and that all parameters/classes still match the documentation snippet.
3. **`Module:Keyword`**, `Template:Keyword infobox`, `Module:Data_tables`, `Module:Passive_skill` — raw fetch not available; snippets show direct `Module:Infocard` calls and `1class = 'tc -normal'`. Confirm no caller adds/removes header wrappers, blocks, or `info-card` classes after `Module:Infocard` returns.
4. **Rendered/cached pages with keyword infocards** (pages using `Template:Keyword infobox`, and `Template:Infocard/testcases` if present) and **`Special:WhatLinksHere/Template:Infocard`** — confirm whether any cached or hand-written "legacy" `.info-card` markup exists outside `Module:Infocard` (for example raw HTML or older templates). If yes, selector 2 must remain even after the standard module emits the class.
5. **`MediaWiki:Common.css`**, **`MediaWiki:Common.js`**, **`MediaWiki:Timeless.js`**, and **`MediaWiki:Gadgets-definition` / gadgets** — not attached and not fetchable (403). Check for rules targeting `.info-card*` or setting `text-align`/`background-color`/`box-shadow` on `info-card__body` with specificity between (0,3,0) and (0,13,0), and for scripts that move/remove infocard header children. Also check that the class prefix `info-card--description` is not used by JS.
6. **Parser cache exposure for `info-card--description`** — even after `Module:Infocard` is edited, confirm re-rendered HTML (MediaWiki invalidates pages depending on the module, but outer/CDN caches and hand-written legacy markup need checking) before dropping selector 2.
7. **Print and narrow-screen behavior** — the rule is inside `@media screen`; no change now. When the legacy selector is eventually removed, verify both screen media and the `< 45em` layout are unchanged on sample infocards with/without the class.

## E. Declaration / rule preservation and parse check

- `src/Timeless.css` vs `work/family-1/Timeless.css`: byte-identical (0 changed rules, 0 changed declarations; PostCSS parse OK).
- `future-Timeless.css`: removes only selector 2 and the now-stale keep-legacy comment; the three declarations (`text-align`, `background-color`, `box-shadow`) and all other rules are unchanged; PostCSS parse OK. This future file is not proposed for immediate application.
- No declarations were lost, reordered, or altered in either patch. No `.info-card` declarations outside the line 392 rule are affected.
