# Family 3 — repeated top-level table type list

Source: `.cache/goose/timeless-simplify/src/Timeless.css` (3,401 lines, 86,694 chars,
86,700 bytes, attached live file). Work file: `work/family-3/Timeless.css`.
Patch: `work/family-3/timeless.patch`. Template notes: `work/family-3/templates.md`.

## A. Scope, inventory and coverage

### A.1 Repeated positive type-list rules (all found: 5)

The fragment `table:is( .wikitable, .cargoTable, .mw-datatable, .item-table, .guide-table, .quest-table, .responsive-table ):not( table table )` (129 chars) occurs in five source selectors in section 11:

| # | Original line | At-rule block | Selector qualifiers | Rule content |
|---|---|---|---|---|
| 1 | 1969 | first `@media screen` | base selector | top-level table density vars, box-sizing, padding, tabular-nums, line-height; nested thead/tbody/tfoot cell rules; nested hoverbox / broken-media rules (families 2 conditions kept verbatim); nested media queries |
| 2 | 2097 | `@media screen and ( min-width: 1100px )` | `:not( .quest-table, .navbox, .navbox-inner )` | `width: auto` on table; `width: auto` on `col`, `colgroup`, `colgroup > col`, `th`/`td` with `[width]` |
| 3 | 2111 | second `@media screen` | none | `&.item-table > :is( thead, tbody ) > tr` modifiers; `&:has( > tbody > tr > td > .passive-line )` cell alignment; `&.wiki-table--versions, &.responsive-table:has( align='center' + ul )` first-column centering |
| 4 | 2139 | `@media screen and ( width < 1100px )` | `.item-table > :is( thead, tbody ) > tr` | `th[data-sort-type='number']`, `th:has( > .tooltip img )` width 1%; `td.-mod:last-child:has( ... )` width 16% |
| 5 | 2152 | `@media screen and ( max-width: 740px )` | none | mobile broken-media wrap; first-column widths 25% and 40%; sticky first column + zebra/hover first-column backgrounds for large item hoverboxes; `td.-mod`/`td.-help` min-width |

No other rule in the file repeats this exact list. Every occurrence was checked with
grep for `responsive-table`, `guide-table`, `cargoTable`, `mw-datatable`, `item-table`,
`quest-table` across all 3,401 lines.

### A.2 Related class-list occurrences that are NOT this repeated pattern (left unchanged)

These mention one or more of the seven classes, but they are not copies of the repeated
positive top-level list. They belong to the base table rules, nested qualifiers, or
`.content-table` wrappers:

- Lines 1859–1944: base `.wikitable`, `.mw-datatable`, `table.cargoTable`, `.mw_metadata`
  shell/header/zebra rules. Different, single-class selectors; not top-level article table
  list repetition.
- Line 1979 `&:is( .item-table, .skill-progression-table, .cargoTable )` (adds
  `.skill-progression-table`, not in the main list); line 2023
  `&:is( .quest-table, .navbox, .navbox-inner )`; line 2112 `&.item-table > ...`; line 2130
  `&.responsive-table:has(...)`; line 2169 `&.item-table:has(...):not(...)`: nested
  qualifiers that remain inside the one outer rule after this change.
- Lines 2213–2214: `.content-table:has( > :is( table:not( .quest-table ), .c-responsive-table ) )`
  and `.c-responsive-table__scroll:has( > table )` scroll wrappers.
- Lines 2223–2225: phone-density rule
  `.content-table > table.wikitable:not( table table, .item-table, .skill-progression-table, .guide-table, .quest-table, .cargoTable, .mw-datatable, .responsive-table, .navbox, .mw-collapsible, .sortable )`.
  This is a different pattern: the subject is `.wikitable`, the list is a negated superset
  with four extra classes, and it occurs once. Left for the `.content-table` / table wrapper
  owner (family 6). The optional hook below would also help this rule only if its extra
  classes were handled separately; not changed here.
- Lines 2231, 2236, 2244, 2855: `.content-table > .item-table`,
  `:is( .content-table, .c-responsive-table__scroll ) > table:is( .wikitable, .item-table, .mw-datatable )`,
  `body.ns-0.action-view .mw-parser-output .content-table:has( > table.quest-table )`,
  and the `.content-table` focus rule. These are short, single-purpose lists.

### A.3 Coverage counts

- Source selectors with the repeated long list: **5 → 1** (4 copies removed, 80% fewer copies).
- Affected region (the five contiguous table blocks, original lines 1969–2193):
  - Source rule nodes: **45 → 43** (4 top-level wrapper rules removed; 2 nested qualifier
    rules added for `&:not(...)` and `&.item-table ...`; all inner rules kept).
  - Source selectors (including selector-list alternatives): **50 → 48**.
  - Declarations: **70 → 70** (identical property, value and `!important` order).
- Whole-file flattened CSS: **530 rules / 1,198 declarations** before and after.
- File size: 3,401 → 3,395 lines; 86,694 → 86,077 chars (−617, −0.71%);
  86,700 → 86,083 bytes.
- Rules simplified: 5 top-level rules consolidated into 1 outer rule with nested
  `@media` blocks and `&` qualifiers. 4 long selector copies eliminated.

## B. Concrete replacement

### B.1 Applied CSS-only rewrite (no template change, safe to deploy alone)

Keep the first outer rule (new line 1969, unchanged selector) open, and move the bodies of
rules 2–5 into it as nested rules at the end of its body, in their original order:

1. `@media screen and ( min-width: 1100px ) { OUTER:not(...) { ... } }` becomes
   `@media ( min-width: 1100px ) { &:not( .quest-table, .navbox, .navbox-inner ) { ... } }`
   inside OUTER (new lines 2094–2106).
2. The separate `@media screen { OUTER { &.item-table ..., &:has(...passive-line),
   &.wiki-table--versions, &.responsive-table:has(...) } }` becomes those same nested rules
   directly in OUTER (new lines 2108–2130).
3. `@media screen and ( width < 1100px ) { OUTER.item-table > :is( thead, tbody ) > tr { ... } }`
   becomes `@media ( width < 1100px ) { &.item-table > :is( thead, tbody ) > tr { ... } }`
   (new lines 2132–2143).
4. `@media screen and ( max-width: 740px ) { OUTER { ... } }` becomes
   `@media ( max-width: 740px ) { ... }` directly in OUTER (new lines 2145–2185).

`screen and` is removed from the nested media queries because the outer rule is already
inside `@media screen`. Native nesting ANDs the conditions: `screen and (X)` is identical
to `screen` + `(X)`. The outer rule remains inside the original first `@media screen` and
closes before `.client-js .sortable` (new line 2189).

No declarations, hoverbox conditions, or non-table rules were changed. The moved bodies
keep their original comments and relative order. Indentation uses the file's existing
style (tabs; nested `@media` at two tabs inside a one-tab rule; rules and declarations one
tab deeper).

**Before → after selector forms**

| Original top-level selector (one per rule) | Replacement |
|---|---|
| `OUTER` (line 1969) | `OUTER` (unchanged) |
| `OUTER:not( .quest-table, .navbox, .navbox-inner )` | nested `&:not( .quest-table, .navbox, .navbox-inner )` under `@media ( min-width: 1100px )` |
| `OUTER` (line 2111) | direct nested rules under `OUTER`; no extra qualifier |
| `OUTER.item-table > :is( thead, tbody ) > tr` | nested `&.item-table > :is( thead, tbody ) > tr` under `@media ( width < 1100px )` |
| `OUTER` (line 2152) | direct nested rules under `@media ( max-width: 740px )` |

where `OUTER` = `#mw-content .mw-parser-output table:is( .wikitable, .cargoTable, .mw-datatable, .item-table, .guide-table, .quest-table, .responsive-table ):not( table table )`.

**Specificity** (`@csstools/selector-specificity`, a,b,c = ID,class,type):

- `OUTER`: (1,2,3) before and after.
- `OUTER:not( .quest-table, .navbox, .navbox-inner )`: (1,3,3) before and after.
- `OUTER.item-table ... > th[data-sort-type='number']`: outer (1,3,5) before; after nesting
  resolves to `.item-table:is(OUTER) > :is(thead,tbody) > tr > th[...]`, also (1,3,5);
  the flattened descendant `tr > th[...]` rule is (1,4,6) before and after.
- `OUTER.item-table > ... > td.-mod:last-child:has(...)`: (1,6,7) before and after.
- All 70 declarations and all rules in the affected region keep their exact specificity.

### B.2 Optional hook `p2w-table` (designed, NOT applied)

New short selector (one remaining occurrence at new line 1969):

```css
#mw-content .mw-parser-output table.p2w-table:not( table table )
```

- Specificity (1,2,3), equal to the current `OUTER` (the 7-class `:is()` list contributes
  only (0,1,0), the same as one `.p2w-table` class). All nested variants keep their current
  selectors and specificity.
- Exact attribute to emit: class token `p2w-table` on the `<table>` start tag, for example
  `<table class="wikitable sortable p2w-table">`. Add it to every `<table>` that has one of
  `.wikitable`, `.cargoTable`, `.mw-datatable`, `.item-table`, `.guide-table`,
  `.quest-table`, `.responsive-table`. Nested tables may also get the token because
  `:not( table table )` still limits matching to top-level tables; skipping nested tables at
  emit time is also valid.
- Where it must come from:
  - `.wikitable`, `.mw-datatable`: raw wikitext tables (`{| class="wikitable"`) parsed by
    MediaWiki core, including tables emitted by templates/modules using table syntax.
    No template can add a class to every raw wikitext table. A MediaWiki core parser/skin
    change or editing every page is required. Not wiki-editable from Timeless.css alone.
  - `.cargoTable`: generated by the Cargo extension's query table formats. Needs Cargo
    extension support/change or a Cargo template format that emits the class; a normal
    template wrapper cannot modify Cargo's inner `<table>` tag. Check the installed Cargo
    version and templates using `{{#cargo_query:...}}` on the wiki.
  - `.item-table`, `.guide-table`, `.quest-table`, `.responsive-table`: templates and/or
    Scribunto modules on poe2wiki, plus any raw wikitext using those classes. The exact
    template/module pages must be identified on the wiki; they cannot be read here.
    Typical edits: add the token to the table's class attribute in wikitext, or add
    `:addClass( 'p2w-table' )` to the `mw.html` table element in Lua.
- Why not applied: raw `wikitable` and `.mw-datatable` tables are produced by MediaWiki core
  from ordinary wikitext, and Cargo emits `.cargoTable` from its extension code. Without a
  server-side emitter there is no proof that every matching table would get `p2w-table`;
  dropping the old list would lose styles on unmarked tables. The CSS-only rewrite above
  removes the repetition with no emitter dependency. See `templates.md` for the conditional
  edits and migration order if the hook is adopted later.

## C. Zero-regression correctness argument

### C.1 Matching set

The applied rewrite changes only rule nesting; every selector that matched before resolves
to the same selector (or a spec-equivalent form) after flattening:

- `OUTER` itself is untouched.
- Nested `&:not( .quest-table, .navbox, .navbox-inner )` under `OUTER` resolves to
  `OUTER:not( .quest-table, .navbox, .navbox-inner )`. The older flattening
  (`edition: '2021'`, `noIsPseudoSelector: true`) produces exactly that selector; the
  current 2024-02 nesting desugaring produces `:is(OUTER):not(...)`. Because `OUTER` is one
  complex selector, `:is(OUTER)` matches the same element as `OUTER` and has the same
  specificity (1,2,3).
- Nested `&.item-table > :is( thead, tbody ) > tr` under `OUTER` resolves to
  `OUTER.item-table > ...` (2021) or `.item-table:is(OUTER) > ...` (2024-02): same elements,
  same specificity (the class and `:is(OUTER)` may be in either compound order).
- Direct nested rules `&.item-table ...`, `&:has( > tbody > tr > td > .passive-line )`,
  `&.wiki-table--versions, &.responsive-table:has(...)` resolve exactly as in the original
  rule 3 (same `&` + parent selector).
- Direct nested rules under `@media ( max-width: 740px )` and the nested
  `@media ( width < 1100px )` / `@media ( min-width: 1100px )` blocks combine with the
  enclosing `@media screen` to the original media conditions. No new media feature is used.

DOM assumptions (all already true for the original selectors):

- `#mw-content` exists on article views and contains `.mw-parser-output`.
- Target tables are `<table>` elements inside `.mw-parser-output` with one of the seven
  class tokens; a top-level table is a `<table>` with no `<table>` ancestor
  (`:not( table table )`).
- Media queries evaluate against the same viewport as before (`screen`, width thresholds
  1100px and 740px); the rewrite moves the conditions into nested `@media` but keeps them
  conjoined with the same outer `@media screen`.
- No assumption is made about which templates emit the classes, because the applied change
  keeps the original class list and match condition.

### C.2 Cascade, specificity and order (measured)

Verification scripts in `work/family-3/`:

- `check-exact.mjs` flattens both files with PostCSS 8 + postcss-nesting 14.0.3
  (`edition: '2021'`, `noIsPseudoSelector: true`), merges nested media conditions, normalizes
  selector whitespace, and compares the ordered list of (at-rule conditions, resolved
  selector, declarations). Result: **rules 530 vs 530, total diffs 0**.
- `stats.mjs` flattens with the default 2024-02 nesting rule and compares specificity,
  media conditions, declarations, and selectors. Result: **530 rules both; 1,198
  declarations both; 0 declaration diffs; 0 specificity diffs; 0 media diffs after
  canonicalizing nested `@media` conjunctions; 4 selector string diffs**, all caused by the
  spec-mandated `:is(parent)` wrapper on the two `&`-compound merges:
  - flattened index 321: `OUTER:not(...)` → `:is(OUTER):not(...)`, specificity 1,3,3 → 1,3,3
  - flattened index 322: `[width]:is(:is(OUTER...))` → same with `:is(OUTER)`, 1,4,6 → 1,4,6
  - flattened index 327: `:is(OUTER.item-table > ...)` → `:is(.item-table:is(OUTER) > ...)`,
    2,8,13 → 2,8,13
  - flattened index 328: same wrapper, 1,6,7 → 1,6,7
- Order: the five original blocks are contiguous (only block delimiters between them). The
  moved bodies are appended at the end of `OUTER` in the original order (base rule's own
  nested rules, then min-width 1100, then the screen-qualified rules, then width <1100,
  then max-width 740, then `.client-js ...`). The flattened index-by-index comparison proves
  every rule and every declaration stays in the same cascade position.
- Declarations: 70 in the affected region before and after; entire file 1,198 both; the
  declaration lists are identical in order (properties, values, `!important`).

### C.3 Edge cases preserved

- Top-level-only matching: `:not( table table )` stays in the single outer selector, so
  nested tables remain excluded.
- `.quest-table`, `.navbox`, `.navbox-inner`: still excluded from the min-width 1100px
  `width: auto` rule through the nested `&:not(...)`.
- `.skill-progression-table`: was never in the positive list; its dense-spacing and
  max-width 899px rules are untouched (they are nested inside the outer rule already).
- Cargo tables (`.cargoTable`), `.mw-datatable`, `.wikitable`, `.item-table`,
  `.guide-table`, `.quest-table`, `.responsive-table`: all still match through the single
  outer list.
- `.content-table` wrappers and the `@media ( max-width: 480px )` phone-density rule are
  untouched (separate rules below).
- JavaScript-added classes/states cost nothing here: the flattened selector set is
  equivalent for any DOM state, including hover/focus rows and responsive wrappers.

## D. Unverified items and what must be checked on the wiki

The live wiki is blocked by its bot challenge. Nothing below was fetched, rendered, or
edited live.

1. **Applied CSS-only rewrite:** no template or wiki page needs to change. There is no live
   render check. A visual spot check by an editor after deployment would confirm the
   existing styling on pages containing a top-level `.wikitable`, a `.cargoTable`, an
   `.item-table`/`.guide-table`/`.quest-table`/`.responsive-table`, a nested table, and a
   `.quest-table`/`.navbox` table at widths below 740px, between 740px and 1099px, and at
   1100px or wider. This is optional because the flattened CSS is identical; no command is
   needed from Fábio.
2. **Optional `p2w-table` hook (not applied):**
   - MediaWiki core table parsing: confirm the installed MediaWiki version and whether any
     server-side hook can add a class to tables parsed from raw wikitext (not available
     through wiki pages).
   - Cargo extension: check the installed Cargo version and the templates that call
     `{{#cargo_query:...}}` with table output; confirm whether Cargo can emit an extra
     table class or whether an extension change is needed. Exact template pages must be
     found on the wiki.
   - Emitters of `.item-table`, `.guide-table`, `.quest-table`, `.responsive-table`: exact
     template and Scribunto module pages are unknown here. Search the wiki (template/module
     source search for those class names) and list every emitter before adding the hook.
   - Raw wikitext usage of all seven classes (including `{| class="wikitable"`): must be
     audited on the wiki (e.g. search `insource:`) because templates cannot cover raw
     tables.
   - Name collisions: `p2w-table` is absent from the attached `Timeless.css` (verified by
     grep; `p2w-` is unused there). `MediaWiki:Common.css`, `MediaWiki:Common.js`,
     `MediaWiki:Timeless.js`, gadgets, and all wiki templates were not available; search
     them for `p2w-` before using the hook.
3. **Related lists outside this family:** the phone-density list at original lines 2223–2225
   and `.content-table` rules (original lines 2213–2244) could later use the same hook if
   the extra classes there get their own handling; they are untouched here and need the
   same emitter audit.

## E. Preservation and parse-check summary

- PostCSS 8.5 + postcss-nesting 14.0.3 default parse of both files: **no errors, no
  warnings**.
- Flattened rule count 530 → 530; declaration count 1,198 → 1,198.
- `check-exact.mjs`: 0 differences in ordered flattened rules/declarations/media conditions.
- `stats.mjs`: 0 declaration diffs, 0 specificity diffs, 0 media diffs, 4 expected
  `:is(parent)` selector-wrapper diffs with equal specificity.
- Long-list occurrences: 5 → 1. No rules lost; all 70 declarations in the five original
  blocks are present in the new nested structure. No `p2w-` class was added to the CSS.
- Files: `Timeless.css` (3,395 lines, 86,077 chars, 86,083 bytes),
  `timeless.patch` (142 lines, 4,817 bytes), `templates.md`, `report.md`, plus verification
  scripts `check-exact.mjs`, `check-flatten.mjs`, `stats.mjs`, `counts.mjs`, `diffsel.mjs`.
