# Timeless.css selector simplification plan

Date: 2026-12-26. Source: attached live `MediaWiki:Timeless.css` from
poe2wiki (3,401 lines, 86,694 chars, 86,700 bytes, SHA-256
`2b58650d1e535815ed61bb931adecff0a0944e7d5540c968bfbda8e8157dd5f4`).
Goal: make the complex selectors shorter with no change to the rendered result
or behavior on any page.

> **STATUS: NOT READY TO APPLY.**
>
> The CSS artifacts and deliverables from commits `16abc7a5`, `f120ffda` and
> `b51c04aa` are a **baseline only**. Do not apply them. They still contain the
> RCFilters selector bug (parent `.mw-rcfilters-ui-filterWrapperWidget` hoisted
> outside `:is()`, which changes hover/focus on extra DOMs), and the
> verification scripts and docs have the known errors found in the interrupted
> review. The second review also found real CSS bugs that are not fixed in
> those artifacts.
>
> **Next action:** do the fixes in step 1 of "Work plan" first, in order. Then
> do the remaining CSS fixes, browser tests, cleanup and hooks in steps 2-6.
> This update changes only `plan.md`. No CSS file, patch, verification script,
> report, template, module or live wiki page was changed.

## Constraints and acceptance

- Maximum CSS nesting depth is 2: a top-level rule may contain at most two
  nested levels. Do not add a third nested level. Count nested style rules and
  nested at-rules (such as `@media`) when checking depth. This limit applies to
  every planned CSS rewrite or cleanup in this plan, including fixes,
  dead-weight deletion, `@media screen` removal, structure consolidation and
  hook work. If a rewrite would need a third nested level, flatten nested
  selectors or split the rule instead.

## Current status and accepted direction

- Current CSS outputs (`Timeless.css`, `Timeless.safe.css`), patches and
  verification outputs are **not ready**. They need the RCFilters fix,
  verification/doc corrections and the second-review CSS fixes before any
  application or new patch generation.
- No template, module or live wiki page has been edited. The plan below
  records the answers from the read-only module/template survey; it does not
  implement them.
- New hooks use class tokens with the `p2w-` prefix. Classes win over data
  attributes for all proposed boolean hooks: same specificity, consistent
  naming, and no value parsing. Keep old classes and old selectors until
  pages are purged or re-rendered and all emitters are verified.
- Stop and test in a live browser before deleting dead weight or changing
  visual states. Do not change `[width] { width: auto }` blindly.
- Print styling is out of scope. No print-specific rules are planned.

## Live facts recorded from checks on 2026-12-26

These facts came from the earlier live checks and the read-only survey. Anything
not listed as verified below is still on the "Unverified items" list.

- Live `MediaWiki:Timeless.css` is revision 149357. Its API content SHA-256
  `3ec4b96a8babef4fe916658000366ef8e53f6cba92627774192f7f3ba92e34d9`
  matches `source/Timeless.css` with the final newline removed. The source file
  hash is the base hash above.
- `Module:Item link` (revision 113041) has the large branch at **lines
  148-153**. `Module:Passive skill link` (revision 110344) has it at lines
  255-260. `Module:Skill link` (revision 61171) has it at lines 334-339, and
  its display span emits `c-item-hoverbox__display`. Their `/sandbox` modules
  also emit the old `--large` classes.
- `Module:Infocard` (revision 111093) emits the root `.info-card` plus
  `args.class`, and the header/card/body/block/below markup. It does **not**
  emit `info-card--description`, `tc` or `-normal`. `info-card--description`
  currently appears only in `Timeless.css`; it has zero emitters. Known callers
  are `Template:Infocard`, `Module:Keyword`, `Module:Data_tables`,
  `Module:Passive skill` and `Template:Keyword infobox`; wrappers and callers
  are not fully verified.
- `Module:Item table` live line 2122 emits `wikitable sortable item-table` and
  uses `args.responsive`. Result rows use `h.item_link`; header `colspan` is
  used only for atlas tier/level=5, and no `rowspan` was seen. Error paths can
  omit the hoverbox even when `args.large` is set. The full module source is
  still needed.
- Sitewide `p2w-` search has 0 hits. `MediaWiki:Common.css` lines 1622-1626
  use the old item/skill `--large` classes and have no `p2w-`. `Common.js`
  moves hoverbox displays to `#hoverbox-displays-*`. The responsive-tables
  gadget wraps `.responsive-table` tables in
  `div.c-responsive-table > div.c-responsive-table__scroll` after load and adds
  `c-responsive-table__table`. The full `Common.js` table code was not read.
- `content-table` appears live only in `Timeless.css` and a sandbox stylesheet;
  no live template or module emitter is verified. Old large classes appear
  only in the link modules, their sandboxes and CSS.
- Rendered live pages sampled: `Chaos Orb`, `Energy Shield`, `Physical`,
  `Trial of the Sekhemas`, `Special:RecentChanges` and `Special:Search`. No
  rendered page with a large skill hoverbox was found yet.

## Files

| Path | Status and purpose |
| --- | --- |
| `plan.md` | This combined plan and roadmap. Updated in this turn only. |
| `Timeless.css` | Baseline combined CSS artifact from the first pass. **Not ready to apply.** Contains the RCFilters bug and the second-review bugs below. |
| `Timeless.safe.css` | Baseline CSS-only artifact from the first pass. **Not ready to apply.** Same RCFilters and second-review bugs. |
| `source/Timeless.css` | Exact attached live base, used as patch base. Unchanged. |
| `source/selectors-ranked.txt` | Attached ranked selector list. Unchanged. |
| `patches/01-timeless-css-only.patch` | Source to `Timeless.safe.css`. **Stale/not ready**; regenerate after fixes. |
| `patches/02-timeless-hoverbox-hooks.patch` | `Timeless.safe.css` to `Timeless.css`. **Stale/not ready**; regenerate after fixes. |
| `patches/Timeless.css.patch` | Source to `Timeless.css` in one patch. **Stale/not ready**; regenerate after fixes. |
| `patches/not-ready/*` | Gated designs (`infocard-legacy-removal.patch`, `p2w-sticky-first.patch`, `p2w-table.patch`). Do not apply with the combined patch. Some are stale after fixes. |
| `template-changes.md` | Staged Lua edits and checks. **Needs correction:** stale `Module:Item link` line references (says 142-147; live is 148-153), sandbox modules missing, old-class retention notes, and the other doc corrections in step 1. |
| `reports/family-{1..6}.md` and `-templates.md` | Baseline subagent reports. Useful evidence, but **not authoritative** until counts, line refs, content-table notes and specificity notes are corrected. |
| `verification/` | Verification scripts, pinned tool list, JSON/text outputs and report. **Outputs are invalid as a gate** until `verify.mjs` and `parse-check.mjs` are fixed and rerun. |

## Work plan (accepted order)

Every planned rewrite and cleanup in this work plan must obey the maximum CSS
nesting depth of 2: a top-level rule may contain at most two nested levels. Do
not add a third nested level. If a rewrite would need a third level, flatten
nested selectors or split the rule instead.

### 1. Fix the current deliverables before any application

Do this before any new CSS application or new hook work.

#### 1.1 Fix the RCFilters selector in both CSS artifacts

The nested RCFilters selector around source lines 3032-3033 (flattened artifact
lines 3031-3032) currently reads, inside
`#mw-content-text .mw-rcfilters-ui-filterWrapperWidget`:

```
:is( .oo-ui-tagItemWidget .oo-ui-buttonElement-button,
     .oo-ui-buttonElement-frameless > .oo-ui-buttonElement-button ):is( :hover, :focus, :active )
```

The parent wrapper was hoisted outside `:is()`. In the old selector, the
wrapper had to be an ancestor of the tag item or frameless element. In the new
selector, the tag item or frameless class can be outside the wrapper, or the
wrapper itself can carry the frameless class. Counterexample DOMs:

- `#mw-content-text > .oo-ui-tagItemWidget > .mw-rcfilters-ui-filterWrapperWidget > button.oo-ui-buttonElement-button`
- `#mw-content-text > .mw-rcfilters-ui-filterWrapperWidget.oo-ui-buttonElement-frameless > button.oo-ui-buttonElement-button`

Both match the new selector and did not match the old one.

Fix:

- Keep the wrapper anchor in every branch. Use
  `:is( & .oo-ui-tagItemWidget .oo-ui-buttonElement-button, & .oo-ui-buttonElement-frameless > .oo-ui-buttonElement-button ):is( :hover, :focus, :active )`
  inside the wrapper rule, or write the full repeated branches. Check the
  flattened selector with the fixed nested-`:is()` expansion.
- Apply the fix in **both** `Timeless.safe.css` and `Timeless.css`.
- Regenerate `patches/01-timeless-css-only.patch`,
  `patches/02-timeless-hoverbox-hooks.patch` and
  `patches/Timeless.css.patch` from the fixed files.
- Add a regression case for the two counterexample DOMs to the verification
  checks. Check that no other complex-selector `:is()` hoist remains.
- Keep the fixed selector within the maximum nesting depth of 2; do not add a
  nested level when anchoring the wrapper branches.

#### 1.2 Fix `verification/parse-check.mjs` and `verification/verify.mjs`

- `parse-check.mjs` is currently a no-op: it does not await PostCSS and does
  not exit nonzero on broken CSS. Make it await
  `postcss( ... ).process( css, { from: ... } )`, catch/print the error and
  exit nonzero. Test it with intentionally broken CSS and require a nonzero
  exit.
- `verify.mjs` must:
  - gate rule-order swaps, not only report moves. Allow only the documented
    moves (family 5 gallery rule crossing the higher-specificity inner-media
    rule, and family 2 clamp move crossing rules that do not set the same
    property on the same element) and fail on any other rule-body or order
    change;
  - include `@font-face` blocks and other direct at-rule declarations, not only
    style-rule bodies;
  - assert hook replacement counts instead of accepting any count. Check the
    expected old large-hoverbox lists (the three-list and two-list forms) and
    the expected final `p2w-hoverbox-large` / `p2w-hoverbox-large-ip` counts;
  - expand nested `:is()` correctly, including anchored `& ...` branches
    inside `:is()`. Do not hoist an outer ancestor outside a complex `:is()`
    branch. Keep the atomizer accurate for compound selectors, `:not()`,
    `:has()` and `:is()`;
  - fix the other known review defects: `contextKey` splitting negated media
    conditions, the dead `ok` expression, the independent checker's naive
    `:is()` expansion, and the report statement about three branch pairs
    instead of six rules losing one entry;
  - enforce the maximum CSS nesting depth of 2: a top-level rule may contain at
    most two nested levels; fail if a nested style rule or nested at-rule
    creates a third nested level;
  - compare source order with an LIS/allowlist that fails on unexpected moves,
    and report real counts.
- Rerun verification on both `Timeless.safe.css` and `Timeless.css` after all
  CSS fixes. Update `verification/report.md`, JSON/text outputs and recorded
  hashes/counts.

#### 1.3 Correct the docs and live references

Correct these in `plan.md`, `template-changes.md`, `reports/*` and
`verification/report.md` as applicable:

- Live module line refs: `Module:Item link` large branch is **148-153** (not
  142-147). Also check `Module:Passive skill link` 255-260 and
  `Module:Skill link` 334-339, and add their `/sandbox` modules.
- Wrong family counts: family 6 has **12** `:has(` occurrences, not 11, and 11
  are kept (total source count is 27). Family 1 owns **12** rules (not 13);
  family 2 owns 30 selector occurrences (not 31); ownership sums to 585
  (12 F1 + 1 shared line 1498 + 30 F2 + 15 F3 + 52 F4 + 17 F5 + 458 F6).
- Family-6 specificity notes: random-modifier-stats is `(0,3,3)` (not the old
  claim), portlet rank 29 is `(0,4,0)`, fix the sortable `:not()` justification,
  and remove the over-strong "consecutiveness" sentence. Also correct family 3
  report specificity from the summed `(2,8,13)` to the real branch values
  `(1,4,6)` / `(1,4,7)`, and family 5's `(1,1,0)` to `(1,2,1)` → `(1,2,0)`.
- `content-table` notes: no live template/module emitter is verified; live
  search finds only `Timeless.css` and a sandbox stylesheet. Correct reports
  that treat candidate modules as confirmed emitters. Record that link
  sandboxes also emit old large classes.
- Stale `Module:Item link` line refs and old-class retention notes in
  `template-changes.md` and reports. Update the live facts above, including
  `Module:Infocard` having no `info-card--description` / `tc` / `-normal`.
- Keep old selectors/classes where cached pages or `Common.css` need them:
  keep `c-*--large` for `Common.css` line 1622 and for retained CSS selectors
  (lines 2113 and 2162), and do not remove old class tokens during module
  edits.

### 2. Fix the three real CSS bugs from the second review

These were verified against the stylesheet; they are not fixed in the current
artifacts. Every fix in this step must keep the maximum CSS nesting depth of 2:
a top-level rule may contain at most two nested levels; do not add a third
nested level.

#### 2a. Missing highlight states

- **RCFilters:** the hover/selected rules are scoped under `#mw-content-text`,
  but the filter popup and overlay live outside that element. Tag items and
  frameless buttons do not change on hover or when selected.
  `--rcfilters-surface` equals the menu background (`--wiki-surface-raised`),
  so the state is not visible even when it matches. Give hover and selected
  states a visibly different surface (a distinct token or explicit color that
  differs from the menu background), and cover the popup/overlay scope
  (`.mw-rcfilters-ui-overlay`, popup and menu scopes) as well as the wrapper.
  Cover hover, focus-visible, active/pressed, selected/toggle-on and
  tag-item/frameless/framed buttons. Test the opened filter popup in a live
  browser and check contrast on the actual menu background.
- **Data tables:** `.mw-datatable tr:hover td` paints `--wiki-surface` (the
  base surface). Odd rows do not change on hover, and even rows lose their
  stripe. Give the hover state a visibly different surface and fix the order or
  scope so odd and even rows both show a hover change. Test a table with odd and
  even rows in a live browser.

#### 2b. Paragraph hide bug

Remove this rule from both CSS artifacts:

```
.page-Path_of_Exile_2_Wiki .mw-parser-output > p:first-child:has( > br:only-child ) {
	display: none;
}
```

`:only-child` ignores text nodes, so real text followed by a trailing `<br>`
also matches and gets hidden. Test the main page DOM before/after.

The stray `<br>` in the main-page wikitext is a separate **manual live edit**.
Do it outside this plan turn, not with an automated patch. After removing the
CSS rule, fix the `<br>` in the wikitext and verify the main page text.

#### 2c. Breakpoint gaps

Audit every media-query pair and use CSS range syntax so fractional widths are
covered:

- `max-width: 850px` paired with `min-width: 851px` leaves widths such as
  `850.5px` unmatched. Use `width <= 850px` with `width > 850px`.
- `max-width: 1099px` paired with `min-width: 1100px` leaves widths such as
  `1099.5px` unmatched. Use `width < 1100px` with `width >= 1100px` (or the
  equivalent `width > 1099px`), consistently.
- Check every pair, including `min-width: 851px` / `max-width: 1099px`, the
  `max-width: 899px` and `max-width: 740px` rules, `max-width: 390px`,
  `@media screen and ( width < 45em )`, and `min-width: 1340px`. Do not leave
  gaps or unintended overlaps.
- The source already uses range syntax in places (`width <= 850px` at line
  1161, `width < 1100px` at lines 2019/2033/2230, `width < 45em` at line 379);
  align every pair with one consistent style.
- Keep any media-query moves or additions within the maximum CSS nesting
  depth of 2; do not add a third nested level.
- Test at 850.5px and 1099.5px in a live browser/devtools and compare computed
  styles. Do this together with step 4 so removing `@media screen` does not
  reorder conditions.

#### 2d. Decide `[width] { width: auto }` under `min-width: 1100px`

The rule is in the long table selector region around source lines 2096-2105:
`&[ width ] { width: auto; }`. Do not change it blindly. Test live table
markup with `width` attributes at 1100px and wider and determine why it is
there:

- If deliberate, add a comment that explains the reason.
- If proven wrong or obsolete, remove it only after the browser test.
- Record the decision and evidence in the plan/report before changing CSS.

### 3. Delete dead weight after devtools tests on live pages

These are static candidates verified in the stylesheet. Delete each only after
a browser computed-style before/after test on live pages. If a page shows any
visible effect, keep the rule and record why. Every deletion or rearrangement
must keep the maximum CSS nesting depth of 2: a top-level rule may contain at
most two nested levels; do not add a third nested level.

1. **`.info-card--description` selector branch** (source line 392) matches
   nothing. Delete the dead branch after the live DOM test. Keep the legacy
   three-`:has()` selector for legacy/cached markup until the
   `p2w-info-card-description` hook has full caller coverage. Update the nearby
   comment. Do not confuse the dead existing class with the proposed new hook.
2. **`.content-table` branches** target a class that no live template or
   module is known to emit (live search: `Timeless.css` and a sandbox
   stylesheet only). Confirm live DOM, then remove `.content-table`-only
   branches (for example around source lines 2213 and 2244). **Keep shared
   rules that also target `.c-responsive-table__scroll`** (for example line
   2236 and the focus-visible rule around line 2855), and keep the gadget-created
   responsive wrappers working.
3. **Base `.sidebar-chunk` box** (source around lines 822-833: background,
   top border, padding, margin) is overridden in all width ranges. It only
   appears in breakpoint gaps, which step 2c removes. Delete the base box
   declarations after testing all widths; keep the child heading rules.
4. **`#mw-header-nav-hack` colors** (source lines 626-630) are followed by
   `display: none` (lines 636-640). Remove the dead background and border
   colors; keep `display: none`.
5. **`#searchInput:focus { outline: 0 }`** loses to the later
   `#searchInput:focus-visible` rule (source line 2848). Remove the dead
   `:focus` outline reset after testing keyboard and pointer focus.
6. **`#mw-searchoptions` and `.mw-search-profile-tabs`** are styled twice with
   the same colors (source lines 2322-2326 and 2378-2380). Keep one copy after
   the computed-style test.
7. **Action icon SVGs used as masks**: the `--wiki-action-icon` data URIs
   (source around lines 1590-1634 and the temporary watch icon at line 1698)
   are used with `mask` / `-webkit-mask`, so `fill="#dfcf99"` and junk
   attributes (such as `color`, `font-family`, `font-weight`, `overflow` and
   inline `style` on the star path) do nothing. Strip the fill and junk
   attributes where safe; keep the mask path shapes, any `fill-rule` needed
   for the shape, and let the color come from `currentcolor`. Do **not** strip
   `fill` from the sort-arrow SVGs in `background-image` (source lines
   2197-2206), because those are painted backgrounds, not masks.

Record before/after computed-style evidence for every deletion and rerun the
fixed verification scripts afterward.

### 4. Remove all `@media screen` wrappers

Fábio does not care about print. Drop the **48** screen-only guards in the
source (`@media screen` wrappers, including
`@media screen and ( ... )`). Keep real conditions: width/range breakpoints,
container queries, hover and pointer conditions.

- Convert `@media screen and ( condition )` to `@media ( condition )`.
- Remove `@media screen { ... }` wrappers and keep the inner rules in place,
  preserving source order and nesting.
- Use range syntax where it removes gaps (step 2c).
- Keep the result within the maximum CSS nesting depth of 2: a top-level rule
  may contain at most two nested levels. Removing wrappers must not create a
  third nested level; flatten nested selectors or split rules if needed.
- Check source order and nesting so screen rendering is identical. Nested media
  conditions must still conjoin as before. Test computed styles at several
  widths and with hover/pointer conditions.
- Verify no `@media screen` remains, and update counts in the reports. Do not
  add print-specific rules.

### 5. Structure cleanup and browser support decision

- Write the long selector once:
  `#mw-content .mw-parser-output table:is( .wikitable, .cargoTable, .mw-datatable, .item-table, .guide-table, .quest-table, .responsive-table ):not( table table )`.
  It is repeated five times in the source at lines 1969, 2097, 2111, 2139 and
  2152. Keep the first outer rule at line 1969 open and nest the other four
  media-query blocks inside it in their original order, watching source order
  and cascade. Existing nested rules (lines 1984/1988) stay where they are.
  After steps 2-4, recheck the flattened selectors and all declarations rather
  than relying on the baseline artifact. **Nesting depth limit:** Count nested
  `@media` blocks and nested style rules as nested levels. The top-level long
  table rule may contain at most two nested levels; do not add a third nested
  level. If nesting the media blocks and their inner selectors would create a
  third level, flatten inner selectors (for example `&[ width ]` or `> ... >
  :is( th, td )` branches) or split those rules instead. Recheck depth after
  moving the media queries.
- **CSS nesting support decision:** CSS nesting, including bare nested
  selectors, needs modern browsers. Chrome 120 / Safari 17.2 are needed for
  bare type selectors; `&` has older minimums (Firefox 117+, per MDN/caniuse;
  not tested here). Record the decision to target modern browsers. **No
  rewrite** unless Fábio asks for legacy browser support.
- Do not plan print-specific rules. Print is out of scope.

### 6. Add hooks in templates and modules from the read-only survey

Source: the read-only survey in turn `f4b723df`. Classes win over data
attributes for all boolean hooks. Use the `p2w-` prefix. Keep old classes and
old selectors until pages are purged or re-rendered and every emitter is
verified. Only a producer that owns the element can emit its hook; a tooltip
template cannot mark its parent `th`.

All CSS rewrites for hooks must also obey the maximum CSS nesting depth of 2:
a top-level rule may contain at most two nested levels; do not add a third
nested level. Do not add a nested wrapper just to group hook selectors.

#### 6.1 Hook table

| Hook | Status | Element / producer | Condition and effect | Specificity, retention and blockers |
| --- | --- | --- | --- | --- |
| `p2w-hoverbox-large` | Designed; in baseline artifacts; **not ready** | Large hoverbox root (`<span class="hoverbox ...">`) in `Module:Item link`, `Module:Passive skill link`, `Module:Skill link` and their `/sandbox` modules | Emit with old `c-item-hoverbox--large`, `c-passive-hoverbox--large` or `c-skill-hoverbox--large`. Replaces the three-class list in the table rule, nested clamp condition and activator rule. Live large branches: 148-153, 255-260, 334-339. | Equal specificity `(0,1,0)`. Keep old `c-*--large` classes because `Common.css` line 1622 and retained selectors need them. Wait for re-render. |
| `p2w-hoverbox-large-ip` | Designed; in baseline artifacts; **not ready** | Large item or passive hoverbox root (never skill) in the same three modules and sandboxes | Add in item and passive large branches, not in skill. Replaces the two-class list in the phone 25% rule. | Equal specificity `(0,1,0)`. Keep old classes. Verify sandbox modules too. |
| `p2w-sticky-first` | Gated (`not-ready/` patch); not in CSS | `<table class="... item-table">` from `Module:Item table` | Emit only when a result row really emits a large item hoverbox **and** no table cell uses `colspan`/`rowspan`. Track actual hoverbox output, not only `args.large`; error rows can lack a hoverbox. Live line 2122 table class, `args.responsive`, `h.item_link`, header `colspan` only atlas tier/level=5, no `rowspan` seen. | Replacing the old sticky selector drops specificity from `(1,7,11)`/`(1,7,12)`/`(1,8,12)` to `(1,5,5)`/`(1,5,6)`/`(1,6,6)`. Pad repeated class plus `:is(table)` to keep old values, and keep the old sticky selector (around line 2162) until all emitters and cached pages have the class. Needs full live source and emitter audit first. |
| `p2w-info-card-description` | Proposed; gated; no hook in CSS | Root `.info-card` from `Module:Infocard` / `Module:Keyword` | Removes the long three-`:has()` legacy selector. Only callers that know the rendered condition can emit it. `Module:Infocard` cannot detect empty `headerleft`/`headerright` after wikitext rendering or the nested `tc.-normal` branch. `Template:Infocard` cannot compute the DOM condition. | Old specificity `(0,13,0)` vs new `(0,4,0)` must be settled/padded. Keep the legacy selector until full caller coverage and `Common.css` info-card rules are checked. The existing `.info-card--description` branch is dead and is deleted in step 3, not reused. |
| `p2w-table` | Staging hook only; gated (`not-ready/` patch) | Module-owned table producers | Put on module-owned tables only. Specificity unchanged `(1,2,3)`. | **Blocked for full replacement** by raw `.wikitable`/`.mw-datatable` tables and Cargo `.cargoTable` tables. Keep the single shared long selector. |
| `p2w-hoverbox-small` | Proposed | `Module:Item link` when a hoverbox is built with `args.large = false` | Replace `:not( .c-item-hoverbox--large )` at line 2113. Keep `.c-item-hoverbox` so the selector has equal specificity. | Verify all small-hoverbox paths and keep old selector during transition. |
| `p2w-passive-table` | Proposed; gated | Table producer when a cell contains `.passive-line` | Removes line 2119 `:has()`. `Module:Passive skill` returns cell content and cannot mark the ancestor table. | Needs live source of `Module:Passive skill table` / `Template:Passive skill table`; verify the table producer owns the ancestor table. |
| `p2w-mod-narrow` | Proposed | `Module:Item table` or other verified cell producer | `td.-mod:last-child` with `.c-skill-hoverbox` or `strong.error` (line 2139). | Verify the producer owns the cell and check specificity before use. |
| `p2w-tooltip-header` | Proposed | Verified `th` producer | `th` containing `.tooltip img` (line 2135). | A tooltip template cannot mark its parent `th`; verify the `th` producer. |
| `p2w-wide-cell` | Proposed | Verified cell producer | Replaces the wide-cell selector around line 2182. | Verify producer owns the cell and specificity. |
| `p2w-mod-nowrap` | Proposed | Verified cell producer | Replaces the modifier-nowrap selector around line 2109. | Verify producer owns the cell and specificity. |
| `p2w-random-modifier-header` | Proposed; optional low priority | First header `th` in `Module:Item/core` | Selector around line 2282 is already short. | Low value; verify source first. |
| `p2w-center-first-col` | Proposed; likely keep CSS-only | Responsive table with a centered first column and `ul` in the last cell | Large specificity drop if replaced by a hook. | Likely keep CSS-only unless a specific producer is verified and specificity is preserved. |
| `p2w-scroll`, `p2w-scroll-quest` | Design only; no verified emitter | `.content-table` / `.c-responsive-table__scroll` wrapper | No verified template or module emits the wrapper class. | Keep CSS-only unless an emitter is found. The dead-weight review also found no live `.content-table` template/module emitter; keep shared responsive-scroll rules. |

#### 6.2 Ranked implementation order

1. **`p2w-hoverbox-large` and `p2w-hoverbox-large-ip`** in `Module:Item link`,
   `Module:Passive skill link` and `Module:Skill link`, plus their `/sandbox`
   modules. Keep old `c-*--large` classes; `MediaWiki:Common.css` line 1622
   still uses them. Do this only after the plan's CSS artifacts are fixed.
2. **`p2w-sticky-first`** on `Module:Item table`. Emit only when a real result
   row emits a large item hoverbox and no cell uses `colspan`/`rowspan`. Track
   actual output, not just `args.large`. Pad specificity to keep the old values,
   and keep the old sticky selector until every item-table emitter and cached
   page has the class. Needs the full live `Module:Item table` source and an
   audit of other emitters first.
3. **`p2w-info-card-description`** on `Module:Infocard` / `Module:Keyword`. It
   can remove the long three-`:has()` legacy selector only where callers know
   the rendered condition. `Module:Infocard` cannot detect empty header
   sides after wikitext rendering or the nested `tc.-normal` branch. Keep the
   legacy selector until full caller coverage, `Common.css` info-card rules and
   the specificity change `(0,13,0)` → `(0,4,0)` are settled.
   `Template:Infocard` cannot compute the DOM condition.
4. **`p2w-table`** on table producers. Specificity is unchanged, but full
   replacement is blocked by raw `.wikitable`/`.mw-datatable` and Cargo
   `.cargoTable` tables. Add it only as a staging hook on module-owned tables.
5. **`p2w-hoverbox-small`** on `Module:Item link` when a hoverbox is built with
   `args.large = false`. Replace the `:not( .c-item-hoverbox--large )` branch
   at line 2113, keeping `.c-item-hoverbox` for equal specificity.
6. **`p2w-passive-table`** on the table producer when a cell contains
   `.passive-line`. It removes line 2119 `:has()`. `Module:Passive skill`
   returns cell content and cannot mark the ancestor table. Need live source of
   `Module:Passive skill table` / `Template:Passive skill table`.
7. **Cell and header hooks** on `Module:Item table` or other verified cell
   producers: `p2w-mod-narrow` (line 2139), `p2w-tooltip-header` (line 2135),
   `p2w-wide-cell` (line 2182), `p2w-mod-nowrap` (line 2109). Verify the
   producer owns the cell and check specificity first. A tooltip template
   cannot mark its parent `th`.
8. **Optional low priority:** `p2w-random-modifier-header` on the first header
   `th` in `Module:Item/core` (selector line 2282 is already short);
   `p2w-center-first-col` on a responsive table with a centered first column
   and `ul` in the last cell (large specificity drop; likely keep CSS-only).
9. **`p2w-scroll` / `p2w-scroll-quest`** for `.content-table` wrappers: no
   verified emitter; keep CSS-only unless one is found.

#### 6.3 Needed live checks before implementing each hook

Check these pages and searches before changing a module or template:

- Live source of `Module:Item table`, `Module:Item table/sandbox` users,
  `Module:Passive skill table`, `Template:Passive skill table`,
  `Module:Modifier table`, `Module:Keyword`, `Module:Data_tables`,
  `Module:Passive skill`, `Module:Monster`, `Module:Item/core`,
  `Template:Navbox` / `Module:Navbox`, quest/guide table templates,
  `Template:Infocard` callers, and the emitters of `.tooltip` and
  `strong.error`.
- `insource` searches for `responsive-table`, `quest-table`, `guide-table`,
  `wiki-table--versions`, `navbox`, `navbox-inner`, `item-table`,
  `random-modifier-stats`, `tooltip`, `data-sort-value`, `-help`, `-mod`,
  and `rowspan`/`colspan` in Module and Template namespaces.
- `MediaWiki:Common.css` item-table / `-mod` rules and `Common.js` table
  scripts.
- A live page with a large skill hoverbox, including interaction states and
  rendered HTML.
- Also confirm the `/sandbox` modules and any other emitter of the old large
  classes.

#### 6.4 Leave CSS-only

These must stay CSS-only, with reasons recorded in the reports:

- Core, Cargo and raw-wikitext table lists (raw `.wikitable`/`.mw-datatable`,
  `.cargoTable`, hand-written tables and cached tables).
- Figures, galleries and broken media.
- Form controls.
- Search and autocomplete.
- RCFilters/OOUI states.
- WikiEditor.
- Sortable and other JS-added classes, and gadget-created
  `.c-responsive-table` wrappers added after load.
- Timeless skin PHP hooks.
- Heading `:target`.
- Main-page hand-written classes.
- Unknown-state scroll/focus rules.

## Baseline from the first pass (commits 16abc7a5, f120ffda, b51c04aa)

**These are historical baseline results, not an application-ready patch set.**
They are kept as evidence and as the starting point for the fixes above. When
the artifacts are regenerated, they must meet the maximum CSS nesting depth of
2; flatten any deeper nesting during the fix pass.

Six subagents worked in parallel, one per selector family. Their results were
merged into `patches/`, `Timeless.safe.css` and `Timeless.css`:

- **Safe CSS-only patch** (`patches/01-timeless-css-only.patch`): intended to
  apply with no template or module change. Output: `Timeless.safe.css`.
- **Hoverbox hook patch** (`patches/02-timeless-hoverbox-hooks.patch`):
  intended to apply after the three link modules emit the hook classes and
  pages are re-rendered. Output: `Timeless.css`.
- **Combined patch** (`patches/Timeless.css.patch`): source to `Timeless.css`
  in one step.
- **Not-ready patches** (`patches/not-ready/`): designs only, kept out of the
  combined CSS because their live conditions are unverified.

Baseline measured result at the CSS level (before the required fixes):

- File size: 86,694 chars, 86,700 bytes, 3,401 lines to 85,357 chars, 85,363
  bytes, 3,399 lines for `Timeless.css`; 85,523 chars, 85,529 bytes for
  `Timeless.safe.css`. Recompute after all fixes.
- 24 source rule nodes rewritten (family 2: 4; family 3: 5 top-level wrappers;
  family 4: 2; family 5: 3; family 6: 10).
- 23 selector sites or branch copies simplified: family 2: 4 resolved
  selector sites plus 1 rule merge; family 3: 4 of 5 long table-list copies
  removed (5 to 1); family 4: 5 selector entries; family 5: 4 resolved
  selectors via nesting plus 1 gallery rule move; family 6: 6 fewer selector
  branches across 9 flattened rules (the RCFilters branch pair is currently
  invalid and must be fixed and recounted).
- Count reductions: 4 copies of the long table-list selector (5 to 1);
  `typeof` tokens 12 to 8; `figure:is(...)` prefix 4 to 2; `:has(` 27 to 26 in
  the baseline, with family 6 owning 12 occurrences and keeping 11; large
  hoverbox class-list references 13 to 2 in the final CSS (three hook class
  references replace them; two remain in kept rules).
- Baseline flattened CSS: 530 to 531 rule bodies (family 5 splits one
  three-selector rule into two), resolved selector entries 761 to 755 (family
  6 merges six branch entries), 529 unique declarations before and after, 0
  declarations lost or changed. See `verification/report.md`, subject to the
  script fixes and corrections above.

## Subagents and coverage (baseline)

All six subagents ran in parallel on 2026-12-26. Their full reports are under
`reports/`; counts below include the corrections from step 1.3.

| Family | Coverage | Rules / selectors (baseline) | Hooks / cleanup |
| --- | --- | --- | --- |
| 1. Info-card | 12 owned rules / 13 selectors, lines 331-397, including ranked line 390 with three `:has()`; shared line 1498 examined. | 0 applied. 1 legacy cleanup gated. | `.info-card--description` branch is dead (zero emitters); delete it in step 3. `p2w-info-card-description` proposed, gated on callers, `Common.css` and specificity. |
| 2. Hoverbox tables | 36 rule nodes in lines 2018-2192; 30 family-2 selector occurrences; 6 generic wrappers owned by family 3; 25 occurrences kept. | 4 source rules applied in baseline (5 in design), 1 rule merged, 4 resolved selector sites use hooks; 1 sticky selector gated. | `p2w-hoverbox-large`, `p2w-hoverbox-large-ip` designed (not ready); `p2w-sticky-first` gated with padded specificity; `p2w-hoverbox-small` and cell hooks proposed. |
| 3. Table type lists | All 5 rules repeating the 7-class top-level list (source selectors 50 to 48 in the region; 45 to 43 rule nodes; 70 declarations unchanged). | 5 top-level rules consolidated to 1; 4 long-list copies removed. | `p2w-table` staging only; full replacement blocked by raw/Cargo tables. Long selector should be written once in the structure cleanup. |
| 4. Form controls | 52 rule blocks (45 with declarations, 7 nesting parents), 70 selector entries (77 with grouping parents), plus ranked line 3262 and edit-form checkbox rules. | 2 rules, 5 selector entries shortened by nesting. | None. Form controls stay CSS-only. |
| 5. Figures and media | Section 10 (17 source rule nodes) and all 12 `typeof` occurrences; 14 source blocks kept. | 3 source blocks changed; 4 resolved selectors rewritten via nesting; 1 rule split; `typeof` 12 to 8; figure prefix 4 to 2. | None. Figures/media stay CSS-only. Specificity note: `(1,2,1)` → `(1,2,0)`, not `(1,1,0)`. |
| 6. Rest of file | Classified 585 rule nodes; owns 458; 27 of top 60 ranked entries; 12 family-6 `:has(` occurrences (1 rewritten at 2213, 11 kept); 38 non-ranked complex rules reviewed. | Baseline says 6 edit blocks, 10 source rule nodes (9 flattened rules), 6 fewer selector branches; recount after the RCFilters fix and dead-weight cleanup. 9 ranked selectors simplified; 18 ranked entries kept with reasons. | None applied in final; `p2w-scroll` design only. Correct B.7 specificity `(0,3,3)`, rank 29 `(0,4,0)`, sortable `:not()` justification, and the "consecutiveness" sentence. |

Total baseline: 24 source rule nodes rewritten; 23 selector sites or branch
copies simplified; 2 hoverbox hooks designed in the final artifact (not ready)
and 1 sticky hook staged outside it. Recompute after all fixes.

## Family equivalence arguments (baseline, with corrections)

Every rewrite described in this section, including nesting changes and hook
substitutions, must obey the maximum CSS nesting depth of 2: a top-level rule
may contain at most two nested levels. Do not add a third nested level.

### Family 1 — Info-card

No CSS change is applied now; the file for family 1 is byte-identical to the
source. The complex selector at source line 392 stays for legacy and cached
markup. The existing short branch `.info-card--description >
.info-card__card > .info-card__body` matches nothing because no live template
or module emits `info-card--description`; it is dead weight for step 3, not a
stable hook. The gated cleanup is not applied: removing the complex selector
would change matching for any card that matches the complex DOM condition but
lacks `info-card--description`, lacks the `.info-card__card` wrapper, or gets
the class too broadly. It would also drop specificity from `(0,13,0)` to
`(0,4,0)`. Because those cases cannot be checked live, the cleanup is not
applied. The proposed `p2w-info-card-description` hook requires a caller that
knows the rendered condition; `Module:Infocard` cannot detect empty
headerleft/headerright after wikitext rendering or the nested `tc.-normal`
branch, and `Template:Infocard` cannot compute the DOM condition. Its condition
needs the same header (`.left:empty + .middle > .subheading`, empty `.right`)
and body (single `.block` with `tc` and `-normal`, directly or as the block's
only element child) plus the standard root/card/body structure. Full proof and
edge cases: `reports/family-1.md`.

### Family 2 — Hoverbox tables

Two changes are designed in the baseline artifacts, plus one gated design.
They are not ready to apply until step 1 is complete and the module edits are
live.

- **Clamp rule merge:** the separate `@media ( width < 1100px )` rule for the
  first-column clamp is nested into the existing `&:has(...)` rule under the
  same media condition. The resolved selector, declaration, specificity
  `(1,5,8)` and media condition are identical. It moves earlier across rules
  that set `width` on the table or `text-align`/`vertical-align` on cells, not
  `width` on first-column cells. Later phone rules (`25%`, `40%`) keep their
  order and specificity.
- **Hoverbox hooks:** `:is( .c-passive-hoverbox--large,
  .c-item-hoverbox--large, .c-skill-hoverbox--large )` becomes
  `.p2w-hoverbox-large` in the table rule, the nested clamp condition and the
  activator rule. `:is( .c-passive-hoverbox--large,
  .c-item-hoverbox--large )` becomes `.p2w-hoverbox-large-ip` in the phone
  25% rule. The hook sits on the same hoverbox root element. Old `:is()` list
  specificity is `(0,1,0)`; one class is `(0,1,0)`. Ancestor chains,
  combinators and declarations do not change. The matched set is equal if and
  only if every emitter of the old classes adds the matching hook class. The
  three module edits implement that condition; the `/sandbox` modules also
  need the hook classes. Live emitters and cache state are unverified, so keep
  old `c-*--large` classes for `Common.css` line 1622 and retained selectors.
- **Sticky selector kept:** replacing `&.item-table:has(...):not(:has(...))`
  with `&.item-table.p2w-sticky-first` would drop specificity from
  `(1,7,11)`/`(1,7,12)`/`(1,8,12)` to `(1,5,5)`/`(1,5,6)`/`(1,6,6)` and
  depends on all `.item-table` emitters and the absence of competing rules in
  unknown stylesheets. The fix is to pad the hook selector (repeated class
  plus `:is(table)`, verified by the checker) to keep the old values. Keep the
  old sticky selector (around line 2162) until all emitters and cached pages
  get `p2w-sticky-first`. The hook condition is real large item hoverbox output
  with no `colspan`/`rowspan` in any cell, not just `args.large`. Do not apply
  the not-ready patch yet.

### Family 3 — Repeated table type list

The first outer rule at source line 1969 stays open. The other four rules that
repeat `table:is( .wikitable, .cargoTable, .mw-datatable, .item-table,
.guide-table, .quest-table, .responsive-table ):not( table table )` (source
lines 2097, 2111, 2139, 2152) become nested rules at the end of its body, in
their original order: nested `@media ( min-width: 1100px )` with `&:not(
.quest-table, .navbox, .navbox-inner )`, the direct screen rules, nested
`@media ( width < 1100px )` with `&.item-table`, and nested `@media ( max-width:
740px )`. After step 4 there is no outer `@media screen`; nested media
conditions conjoin with the outer conditions as before. `&` resolves to
`:is(OUTER)`. `OUTER` is one complex selector, so `:is(OUTER)` matches the same
elements with the same specificity `(1,2,3)`. Nested compound forms keep the
same specificity. Flattened rule order and all declarations are unchanged.
Nested media conditions conjoining with the outer condition must be checked
after `@media screen` removal and range conversion. The single remaining list
still covers any table, including cached or hand-written tables; no emitter
assumption is made. Optional `p2w-table` is blocked for full replacement
because raw `.wikitable`/`.mw-datatable` tables come from MediaWiki core and
`.cargoTable` comes from Cargo. The family 3 report's specificity `(2,8,13)`
was a sum of branches; the real branch values are `(1,4,6)` / `(1,4,7)`.
Keep the nested structure within the maximum CSS nesting depth of 2: a
top-level rule may contain at most two nested levels; do not add a third
nested level. Flatten inner selectors if needed.

### Family 4 — Form controls

Two exact nesting rewrites, no new hooks:

- The three `#mw-content-text ...` search-form focus selectors are nested
  under `#mw-content-text`.
- The `.mw-body :is( input:not(...):not(...):not(...):not(...), select,
  textarea )` and `.mw-body .oo-ui-inputWidget-input` selectors are nested
  under `.mw-body`.

Each parent has a single selector, so nesting produces the same resolved
selectors, specificity and order. The four chained `:not()` input filters are
kept as they are. Folding them into one `:not(a, b, c, d)` would lower
specificity from four attribute selectors to one and was rejected. No
template or module hook is possible for core/OOUI controls.

### Family 5 — Figures and media

Three source rule blocks change, CSS-only:

- The desktop `figure:is( [ typeof~='mw:File/Thumb' ], [
  typeof~='mw:File/Frame' ] )` rule keeps its selector and contains
  `&, > figcaption` and the nested inner-media selector
  `> :is( a, span ):first-child > :first-child:not( .mw-broken-media )`. The
  resolved figure, figcaption and inner-media selectors are identical with the
  same specificity.
- The gallery `.thumb` selector moves to its own rule after the figure block.
  It was originally in the same selector list before the inner-media rule. It
  has specificity `(0,4,0)`; the inner-media selector has `(0,4,2)`. If an
  element matches both, inner-media wins in both orders. Border color is the
  same and background differs, so the swap cannot change the result.
- The mobile `> :is( a, span ):first-child > img` rule is nested inside the
  first-child wrapper rule, keeping the same resolved selector, specificity
  and order.

`typeof` occurrences drop from 12 to 8 and the figure prefix from 4 to 2. The
`figure[ typeof~='mw:File/Thumb' ]:not( [ typeof~='mw:Error' ] ) >
a.mw-file-description::after` rule stays unchanged: an error thumb can also
have `a.mw-file-description`, and a custom-link thumb lacks that class. Broken
media and legacy DOM branches stay. No template hook is possible because
MediaWiki core generates these elements. Correct the family 5 report's
specificity note: the changed split rule is `(1,2,1)` → `(1,2,0)`, not
`(1,1,0)`.

### Family 6 — Rest of the file

All applied baseline edits were intended as CSS-only exact rewrites:

- Three `.wikitable` child rules replace two branches each with
  `:is( .wikitable > tr, .wikitable > * > tr ) ...`. This is the exact union
  of the old branches; each branch has the same specificity `(0,1,2)` or
  `(0,2,2)`.
- The nested `.mw-datatable` zebra rule uses `:is( & > tr, & > * > tr
  ):nth-child( even ) > td`. With the single parent `.mw-datatable`, `&`
  resolves to that parent; expansion gives exactly the two old selectors,
  each specificity `(0,2,2)`.
- `.content-table:has( > :is( table:not( .quest-table ), .c-responsive-table )
  )` becomes `.content-table:has( > table:not( .quest-table ), >
  .c-responsive-table )`. A `:has()` argument list is an OR, equal to the
  direct-child `:is()` union inside it. Both have specificity `(0,1,1)` for
  the `:has()` argument. **Note:** the dead-weight review may remove the
  `.content-table`-only branch after live DOM confirmation; if retained, this
  rewrite stands. Shared rules that also target `.c-responsive-table__scroll`
  stay.
- The RCFilters `#mw-content-text` rules for
  `.mw-rcfilters-ui-filterWrapperWidget` are nested under that single wrapper.
  Two pairs of branches are factored with `:is()`: the tag-item/frameless
  button state branches, and the active/pressed/toggle-on focus branches. Each
  factored `:is()` has the maximum specificity of its old branches, which are
  equal. **The current baseline branch factoring is buggy:** it hoists the
  wrapper outside `:is()` and matches extra DOMs (see step 1.1). Fix it by
  anchoring `&` inside each branch, then recount. Do not treat the baseline
  F6 "6 fewer branches" claim as verified until the fix and new checker run.

Corrections for the family 6 report and related docs:

- Family 6 has 12 `:has(` occurrences, not 11 (line 2252 has two); 1 is
  rewritten at line 2213 and 11 are kept. Source total is 27.
- Fix specificity and justification notes: random-modifier-stats is
  `(0,3,3)`, portlet rank 29 is `(0,4,0)`, the sortable `:not()` justification
  is wrong, and the "consecutiveness" sentence is too strong. Correct the
  report's statement about branch pairs (six rules lose one entry, not three
  branch pairs).
- The ranked F6 selectors kept are dynamic states or specificity-bound chains:
  JS-added sortable classes, `:hover`/`:focus-visible` rows with AND-ed
  `:has()` checks, RTL/LTR pairs, WikiEditor dialog states, and `p2w-scroll`
  candidates with unknown emitters. 11 F6 `:has(` occurrences stay kept (12 total, 1 rewritten).
  `reports/family-6.md` lists each kept item and reason; correct that list
  with the review notes.
- Keep the RCFilters fix, dead-weight cleanup and other family 6 rewrites
  within the maximum CSS nesting depth of 2; do not add a third nested level.

## Combined verification and browser checks

The baseline `verification/report.md` was produced by scripts with the defects
in step 1.2; treat its outputs as **not a valid gate** until the scripts are
fixed and rerun.

After the fixes, verification must show:

- `parse-check.mjs` awaits PostCSS, parses both `Timeless.safe.css` and
  `Timeless.css` without errors, and exits nonzero on broken CSS.
- `verify.mjs` passes on both outputs and gates all changes: atomic
  union-expanded selectors, specificity, at-rule context and declarations form
  the same multiset before/after (with the old hoverbox lists mapped to the
  hook classes for the final comparison), including `@font-face` and direct
  at-rule declarations; unexpected rule-order changes fail; hook replacement
  counts match expected values; nested `:is()` expansion is correct; media
  context and negated media keys are handled correctly.
- Every CSS output meets the maximum CSS nesting depth of 2: no top-level
  rule contains more than two nested levels. Nested `@media` blocks and nested
  style rules count as nested levels.
- Recorded counts after fixes include the single long table selector, the
  hoverbox hook tokens, declaration counts and all allowed rule moves. Do not
  reuse the old counts without rerunning.
- Browser/devtools checks (no live browser is available in this environment;
  these are required manual/live checks):
  - RCFilters popup opened from `Special:RecentChanges`: hover, focus,
    selected/active states on tag items and frameless/framed buttons, compared
    with menu background; check popup/overlay outside `#mw-content-text`.
  - A `.mw-datatable` with odd and even rows: hover must visibly change every
    row and must not erase even-row stripes.
  - Main page `Path_of_Exile_2_Wiki`: real text followed by `<br>` must stay
    visible; paragraph-hide rule gone; stray `<br>` fixed manually in wikitext.
  - Breakpoints at 850.5px and 1099.5px: no unmatched gap; computed styles
    match at boundaries; `@media screen` removal keeps screen rendering
    identical; test hover/pointer media and nesting.
  - Live tests for each dead-weight deletion before/after computed style, and
    visual spot checks for action icons (masks) and sort arrows.
  - `[width] { width: auto }`: live table test at >=1100px before decision.
  - Family 4: `Special:Search` with/without drilldown filters; an edit page.
  - Family 5: `Special:Version` for MediaWiki version and legacy media DOM
    setting; pages with normal thumb, missing/error thumb, traditional and
    slideshow galleries at widths up to 850px.
  - Family 2/3: pages with large item, passive and skill hoverboxes and
    top-level tables at 1100px and wider, 740-1099px, and 740px and narrower;
    nested table; `.quest-table` and `.navbox` tables.
  - `Special:RecentChanges` filter buttons and `Special:Search` form controls.

## Unverified items and pages to check

Nothing below was fetched or rendered from poe2wiki because its anti-bot
challenge returned HTTP 403. These are page checks, not commands to run.

1. **Live CSS base:** `MediaWiki:Timeless.css` must still match
   `source/Timeless.css` (3,401 lines, 86,700 bytes, hash above). Live
   revision 149357 and API hash were recorded; re-confirm before application.
2. **Required hoverbox emitters (before hook CSS):**
   - `Module:Item link` large branch **lines 148-153** (live revision 113041),
     `Module:Passive skill link` lines 255-260 (revision 110344),
     `Module:Skill link` lines 334-339 (revision 61171), plus their `/sandbox`
     pages, `Template:Item link`, `Template:Passive skill link`,
     `Template:Skill link`. Sandbox modules emit the old classes and need the
     same edits.
   - Wiki source search for every emitter of `c-item-hoverbox--large`,
     `c-passive-hoverbox--large`, `c-skill-hoverbox--large` (templates,
     modules, user JS, gadgets).
   - Error paths in the link modules; cached HTML and job queue on pages that
     use large hoverboxes.
3. **Site CSS, JS and gadgets:** `MediaWiki:Common.css` (lines 1622-1626 use
   old item/skill large classes; no `p2w-` confirmed), `MediaWiki:Common.js`
   (moves hoverbox displays to `#hoverbox-displays-*`; full table code not
   read), `MediaWiki:Timeless.js`, `MediaWiki:Gadgets-definition` and gadget
   pages. Check for any `p2w-` prefix use, any JS that adds or removes large
   hoverbox classes, table spans, or infocard classes, and responsive-table
   gadget wrapping after load. Check competing rules named in the family
   reports.
4. **Not-ready infocard cleanup:** `Module:Infocard` (revision 111093; no
   `info-card--description`, `tc` or `-normal`), `Module:Infocard/sandbox`,
   `Template:Infocard`, `Template:Infocard/doc`, `Module:Keyword`,
   `Template:Keyword infobox`, `Module:Data_tables`, `Module:Passive_skill`;
   `Special:WhatLinksHere/Template:Infocard` and rendered keyword infocard
   pages for legacy/cached markup without `info-card--description`; competing
   `.info-card__body` rules between specificity `(0,3,0)` and `(0,13,0)`;
   `Common.css` info-card rules. Edge cases: empty `.left`/`.right` wrappers,
   wrapper order, `:only-child` behavior, branch 2 where the block's only
   element child has `tc -normal`.
5. **Not-ready sticky hook:** full live `Module:Item table` source and the
   whole table builder for every `colspan`/`rowspan` (live line 2122 emits
   `wikitable sortable item-table`, `args.responsive`, row `h.item_link`,
   header `colspan` only atlas tier/level=5, no `rowspan` seen); `Template:Item
   table` and related item/gem table templates; every emitter of `item-table`
   via `insource:"item-table"`; sandbox item-table users; error paths; scripts
   that add spans; rules on first-column cells with specificity between
   `(1,5,5)` and `(1,7,11)` in `Common.css` or gadgets. Track actual hoverbox
   output because error rows can have `args.large` without a hoverbox.
6. **Not-ready table hook:** `Special:Version` (MediaWiki and Cargo versions),
   templates using Cargo query tables, every emitter of `.item-table`,
   `.guide-table`, `.quest-table`, `.responsive-table`, raw wikitext tables
   using the seven classes, and `Common.css`/JS/gadget `p2w-` checks. Raw
   `.wikitable`/`.mw-datatable` and `.cargoTable` block full replacement.
7. **Not-applied scroll hook and `content-table`:** live search found
   `content-table` only in `Timeless.css` and a sandbox stylesheet; no live
   template/module emitter is verified. Candidate pages to check are
   `Module:Item table`, `Module:Modifier table`, `Module:Skill`,
   `Module:Passive skill table`, `Module:Util`, or a `Template:Content table`
   if it exists. Do not assume any is an emitter. Confirm live DOM before
   deleting dead `.content-table` branches; keep shared
   `.c-responsive-table__scroll` rules.
8. **Other hook source checks:** live source of `Module:Modifier table`,
   `Module:Passive skill table`, `Template:Passive skill table`,
   `Module:Keyword`, `Module:Data_tables`, `Module:Passive skill`,
   `Module:Monster`, `Module:Item/core`, `Template:Navbox` /
   `Module:Navbox`, quest/guide table templates, `Template:Infocard` callers,
   and emitters of `.tooltip` and `strong.error`; `insource` searches for
   `responsive-table`, `quest-table`, `guide-table`, `wiki-table--versions`,
   `navbox`, `navbox-inner`, `item-table`, `random-modifier-stats`, `tooltip`,
   `data-sort-value`, `-help`, `-mod`, and `rowspan`/`colspan` in Module and
   Template namespaces; `Common.css` item-table / `-mod` rules and `Common.js`
   table scripts. Test a live page with a large skill hoverbox.
9. **DOM assumptions taken from selector and indexed source, not live HTML:**
   - HTML parsing inserts `tbody` around table rows; the old selectors rely on
     it.
   - The hoverbox root is the `<span>` with the old `--large` class and the
     new hook class; the module edits come from indexed source snippets, not
     fetched live pages. `Module:Skill link` display span emits
     `c-item-hoverbox__display` (live lines 334-356).
   - Info-card header uses sibling `.left`, `.middle`, `.right` wrappers in
     that order; only relevant to the gated cleanup.
   - `Common.js` moves hoverbox displays to `#hoverbox-displays-*`; the
     responsive-tables gadget wraps `.responsive-table` tables after load and
     adds `c-responsive-table__table`. These dynamic DOM states must be
     included in live browser tests.

## Migration order

1. Do all fixes in steps 1-5 first (CSS artifacts, verification scripts and
   docs, second-review bugs, browser-tested dead-weight cleanup, `@media
   screen` removal, structure cleanup and support decision). Do not apply any
   current patch. Regenerate and reverify after the changes.
2. Confirm live `MediaWiki:Timeless.css` equals `source/Timeless.css` (same
   line/byte count and hash). All patches assume that base.
3. Do the manual live main-page wikitext fix for the stray `<br>` separately
   from the CSS patch, and confirm the paragraph-hide rule is gone from CSS.
4. For hook CSS: edit the link modules and their `/sandbox` modules so their
   existing `large` branch also adds `p2w-hoverbox-large`; item and passive
   also add `p2w-hoverbox-large-ip`. Exact conditional Lua is in
   `template-changes.md` after its corrections. These are class additions
   only, so live page output does not change while the old CSS is still
   active. Keep old `c-*--large` classes for `Common.css` line 1622 and cached
   pages.
5. Verify the module sources and sandboxes, check that no other template,
   module, script or gadget emits the old `--large` classes, and wait for page
   caches or the job queue to re-render pages that use large hoverboxes.
   Confirm the new class tokens appear in rendered HTML.
6. Apply the fixed CSS. Apply `patches/01-timeless-css-only.patch` (source to
   `Timeless.safe.css`) and then `patches/02-timeless-hoverbox-hooks.patch`,
   or apply `patches/Timeless.css.patch` once, after the module edits are live.
   The CSS-only patch has no template dependency; the hook CSS must only go
   live after step 5. Keep old selectors/classes until pages are purged or
   re-rendered. The applied CSS must meet the maximum CSS nesting depth of 2
   (a top-level rule may contain at most two nested levels; no third nested
   level).
7. Implement the other hooks only after their individual live checks and
   conditions in step 6. Keep old selectors and classes during each
   transition.
8. **Rollback:** revert the CSS first, then optionally revert the module edits.
   Keep old class tokens and old selectors long enough for cached pages; do not
   delete old classes in the same change as the hook addition.
9. Do not apply anything in `patches/not-ready/` with this change. Each needs
   the checks in `template-changes.md` and the family reports.

No commands are needed from Fábio. The verification scripts are recorded
evidence only.

## What is needed from you

The next action is the fix pass in step 1, not applying the current patches.
The remaining live checks need browser access to poe2wiki: RCFilters popup
highlight states, `.mw-datatable` hover, the main-page trailing-`<br>` case,
breakpoint boundaries, dead-weight computed-style tests, `[width]` behavior,
and a rendered large skill hoverbox. The stray `<br>` in the main-page wikitext
needs a manual live edit. After the live checks, the hook work can move from
designs to verified module/template edits. No PR is opened by this plan update.
