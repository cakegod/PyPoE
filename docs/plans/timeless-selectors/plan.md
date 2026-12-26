# Timeless.css selector simplification plan

Date: 2026-12-26. Source: attached live `MediaWiki:Timeless.css` from
poe2wiki (3,401 lines, 86,694 chars, 86,700 bytes, SHA-256
`2b58650d1e535815ed61bb931adecff0a0944e7d5540c968bfbda8e8157dd5f4`).
Goal: make the complex selectors shorter with no change to the rendered result
or behavior on any page.

## Result

Six subagents worked in parallel, one per selector family. Their results are
merged into one patch set:

- **Safe CSS-only patch** (`patches/01-timeless-css-only.patch`): applies now
  with no template or module change. It rewrites or nests only selectors that
  resolve to the same matching rules with the same specificity and
  declarations. Output: `Timeless.safe.css`.
- **Hoverbox hook patch** (`patches/02-timeless-hoverbox-hooks.patch`): apply
  after three link modules emit the two new hook classes and pages are
  re-rendered. Output: `Timeless.css` (the combined final file).
- **Combined patch** (`patches/Timeless.css.patch`): source to `Timeless.css`
  in one step. Use this instead of 01 + 02 after the module edits are live.
- **Not-ready patches** (`patches/not-ready/`): designs only, kept out of the
  combined CSS because their live conditions are unverified.

Measured result at the CSS level:

- File size: 86,694 chars, 86,700 bytes, 3,401 lines to 85,357 chars, 85,363
  bytes, 3,399 lines for `Timeless.css` (85,523 chars, 85,529 bytes for
  `Timeless.safe.css`).
- 24 source rule nodes rewritten (family 2: 4; family 3: 5 top-level wrappers;
  family 4: 2; family 5: 3; family 6: 10).
- 23 selector sites or branch copies simplified: family 2: 4 resolved
  selector sites plus 1 rule merge; family 3: 4 of 5 long table-list copies
  removed (5 to 1); family 4: 5 selector entries; family 5: 4 resolved
  selectors via nesting plus 1 gallery rule move; family 6: 6 fewer selector
  branches across 9 flattened rules.
- Count reductions: 4 copies of the long table-list selector (5 to 1);
  `typeof` tokens 12 to 8; `figure:is(...)` prefix 4 to 2; `:has(` 27 to 26;
  large-hoverbox class-list references 13 to 2 in the final CSS (three hook
  class references replace them; two remain in kept rules).
- Flattened CSS: 530 to 531 rule bodies (family 5 splits one three-selector
  rule into two rules), resolved selector entries 761 to 755 (family 6 merges
  six branch entries), 529 unique declarations before and after, 0 declarations
  lost or changed. See `verification/report.md`.

## Files

| Path | Purpose |
| --- | --- |
| `plan.md` | This combined plan. |
| `Timeless.css` | Final combined CSS (safe rewrites + hoverbox hooks). |
| `Timeless.safe.css` | CSS-only result; no module dependency. |
| `source/Timeless.css` | Exact attached live file, used as patch base. |
| `source/selectors-ranked.txt` | Attached ranked selector list. |
| `patches/01-timeless-css-only.patch` | Source to `Timeless.safe.css`. |
| `patches/02-timeless-hoverbox-hooks.patch` | `Timeless.safe.css` to `Timeless.css`. |
| `patches/Timeless.css.patch` | Source to `Timeless.css` in one patch. |
| `patches/not-ready/*` | Gated designs; do not apply with the combined patch. |
| `template-changes.md` | Required module edits, migration order, checks. |
| `reports/family-{1..6}.md` | Full subagent reports per family. |
| `reports/family-{1..6}-templates.md` | Full per-family template/module notes. |
| `verification/` | Verification script, pinned tool list, JSON outputs, report. |

## Hook naming and attributes

One naming scheme for new hooks: class tokens with the `p2w-` prefix. No data
attributes are proposed. No element type changes. The attached CSS has no
`p2w-` string. No new hook is added for infocards because
`info-card--description` already exists and is reused.

| Class | State | Element | Meaning / emitter |
| --- | --- | --- | --- |
| `p2w-hoverbox-large` | Applied in `Timeless.css` | Large hoverbox root (`<span class="hoverbox ...">`) | Large item, passive or skill hoverbox. Emit with `c-item-hoverbox--large`, `c-passive-hoverbox--large`, or `c-skill-hoverbox--large` in `Module:Item link`, `Module:Passive skill link`, `Module:Skill link`. |
| `p2w-hoverbox-large-ip` | Applied in `Timeless.css` | Large item or passive hoverbox root | Large item or passive only, never skill. Same modules; item and passive add it, skill does not. |
| `p2w-sticky-first` | Not ready (patch in `not-ready/`) | `<table class="... item-table">` | Table from `Module:Item table` with `args.large`, at least one result row, and no generated `colspan`/`rowspan`. |
| `p2w-table` | Not ready (patch in `not-ready/`) | `<table>` | Every top-level table with one of the seven table classes. Blocked by raw wikitext and Cargo tables. |
| `p2w-scroll`, `p2w-scroll-quest` | Design only | `.content-table` / `.c-responsive-table__scroll` wrapper | Emitter unknown; specificity proof missing. No patch. |
| `info-card--description` | Existing class, reused | Root `.info-card` | Gated legacy selector removal only. No new class. |

Collision check: `p2w-` is absent from the attached file. MediaWiki core uses
`mw-`, and OOUI uses `oo-ui-`; these do not collide by prefix convention.
`MediaWiki:Common.css`, JS pages and gadgets could not be read; they are on
the unverified list. `info-card--description` is existing wiki naming and gets
no parallel hook. No duplicate attribute is proposed; the sticky hook would
sit on the same table as `.item-table`, and the other hooks sit on existing
elements.

## Migration order

1. Confirm live `MediaWiki:Timeless.css` equals `source/Timeless.css` (same
   line/byte count and hash). All patches assume that base.
2. For the hoverbox hook patch only: edit `Module:Item link`,
   `Module:Passive skill link` and `Module:Skill link` so their existing
   `large` branch also adds `p2w-hoverbox-large`; item and passive also add
   `p2w-hoverbox-large-ip`. Exact conditional Lua is in
   `template-changes.md`. These are class additions only, so the live page
   output does not change while the old CSS is still active.
3. Verify the three module sources, check that no other template, module,
   script or gadget emits the old `--large` classes, and wait for page caches
   or the job queue to re-render pages that use large hoverboxes. Confirm the
   new class tokens appear in rendered HTML.
4. Apply the CSS. Apply `patches/01-timeless-css-only.patch` (source to
   `Timeless.safe.css`) and then `patches/02-timeless-hoverbox-hooks.patch`,
   or apply `patches/Timeless.css.patch` once. The CSS-only patch has no
   template dependency; it can also go first if wanted. The hook CSS must only
   go live after step 3.
5. Rollback is the reverse patch. No wiki data or template behavior changes in
   the applied patch set except the three inert class additions.
6. Do not apply anything in `patches/not-ready/` with this change. Each needs
   the checks in `template-changes.md` and the family reports.

No commands are needed from Fábio. The verification scripts are recorded
evidence only.

## Subagents and coverage

All six subagents ran in parallel on 2026-12-26. Their full reports are under
`reports/`.

| Family | Subagent coverage | Rules / selectors simplified (applied) | Hooks |
| --- | --- | --- | --- |
| 1. Info-card | 12 owned rules / 13 selectors, lines 331-397, including ranked line 390 with three `:has()`; shared line 1498 examined. | 0 applied. 1 rule / 1 selector gated. | None new; reuse `info-card--description`. |
| 2. Hoverbox tables | 36 rule nodes in lines 2018-2192; 30 family-2 selector occurrences; 6 generic wrappers owned by family 3; 25 occurrences kept. | 4 source rules applied (5 in design), 1 rule merged, 4 resolved selector sites use hooks; 1 sticky selector gated. | `p2w-hoverbox-large`, `p2w-hoverbox-large-ip` applied; `p2w-sticky-first` gated. |
| 3. Table type lists | All 5 rules repeating the 7-class top-level list (source selectors 50 to 48 in the region; 45 to 43 rule nodes; 70 declarations unchanged). | 5 top-level rules consolidated to 1; 4 long-list copies removed. | Optional `p2w-table` designed, not applied. |
| 4. Form controls | 52 rule blocks (45 with declarations, 7 nesting parents), 70 selector entries (77 with grouping parents), plus ranked line 3262 and edit-form checkbox rules. | 2 rules, 5 selector entries shortened by nesting. | None. |
| 5. Figures and media | Section 10 (17 source rule nodes) and all 12 `typeof` occurrences; 14 source blocks kept. | 3 source rule blocks changed; 4 resolved selectors rewritten via nesting; 1 rule split; `typeof` 12 to 8; figure prefix 4 to 2. | None. |
| 6. Rest of file | Classified all 585 PostCSS rule nodes; owns 458; 27 of top 60 ranked entries; all 11 family-6 `:has(` occurrences; 38 non-ranked complex rules reviewed. | 6 edit blocks, 10 source rule nodes (9 flattened rules), 6 fewer selector branches; 9 ranked selectors simplified; 18 ranked entries and 10 `:has` kept with reasons. | None applied; `p2w-scroll` design only. |

Total: 24 source rule nodes rewritten; 23 selector sites or branch copies
simplified; 2 hooks applied now in the final CSS and 1 staged hook not in it.

## Family equivalence arguments

### Family 1 — Info-card

No CSS change is applied now; the file for family 1 is byte-identical to the
source. The complex selector at line 392 stays for legacy and cached markup.
The existing short selector `.info-card--description > .info-card__card >
.info-card__body` already exists next to it. Removing the complex selector
would change matching for any card that matches the complex DOM condition but
lacks `info-card--description`, or lacks the `.info-card__card` wrapper, or
gets the class too broadly. It would also drop specificity from `(0,13,0)` to
`(0,3,0)`. Because those cases cannot be checked live, the cleanup is not
applied. The gated patch removes only the legacy selector. Its condition
requires the same header (`.left:empty + .middle > .subheading`, empty
`.right`) and body (single `.block` with `tc` and `-normal`, directly or as
the block's only element child) plus the standard root/card/body structure.
Full proof and edge cases: `reports/family-1.md`.

### Family 2 — Hoverbox tables

Two changes are applied, plus one gated design:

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
  three module edits in `template-changes.md` implement that condition; live
  emitters and cache state are unverified.
- **Sticky selector kept:** replacing `&.item-table:has(...):not(:has(...))`
  with `&.item-table.p2w-sticky-first` would drop specificity from `(1,7,11)`
  to `(1,5,5)` and depends on all `.item-table` emitters and the absence of
  competing rules in unknown stylesheets. It is a not-ready design, not in
  `Timeless.css`.

### Family 3 — Repeated table type list

The first outer rule at line 1969 stays open. The other four rules that repeat
`table:is( .wikitable, .cargoTable, .mw-datatable, .item-table, .guide-table,
.quest-table, .responsive-table ):not( table table )` become nested rules at
the end of its body, in their original order: nested `@media ( min-width:
1100px )` with `&:not( .quest-table, .navbox, .navbox-inner )`, the direct
screen rules, nested `@media ( width < 1100px )` with `&.item-table`, and
nested `@media ( max-width: 740px )`. Nested media conditions are conjoined
with the outer `@media screen`, so each media query is identical. `&` resolves
to `:is(OUTER)`. `OUTER` is one complex selector, so `:is(OUTER)` matches the
same elements with the same specificity `(1,2,3)`. Nested compound forms keep
the same specificity. Flattened rule order and all declarations are
unchanged. The single remaining list still covers any table, including cached
or hand-written tables; no emitter assumption is made. Optional `p2w-table` is
blocked because raw `.wikitable`/`.mw-datatable` tables come from MediaWiki
core and `.cargoTable` comes from Cargo.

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
  resolved figure, figcaption and inner-media selectors are identical with
  the same specificity.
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
MediaWiki core generates these elements.

### Family 6 — Rest of the file

All applied edits are CSS-only exact rewrites:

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
  the `:has()` argument.
- The RCFilters `#mw-content-text` rules for
  `.mw-rcfilters-ui-filterWrapperWidget` are nested under that single wrapper.
  Two pairs of branches are factored with `:is()`: the tag-item/frameless
  button state branches, and the active/pressed/toggle-on focus branches. Each
  factored `:is()` has the maximum specificity of its old branches, which are
  equal; all specificities and matching conditions stay the same.

The 18 ranked F6 selectors that were kept are dynamic states or
specificity-bound chains: JS-added sortable classes, `:hover`/`:focus-visible`
rows with AND-ed `:has()` checks, RTL/LTR pairs, WikiEditor dialog states, and
`p2w-scroll` candidates with unknown emitters. Ten of 11 F6 `:has(`
occurrences stay unchanged. `reports/family-6.md` lists each kept item and
reason.

## Combined verification

From `verification/report.md`, run on the committed files:

- PostCSS 8.5.35 + postcss-nesting 14.0.3 parse both `Timeless.safe.css` and
  `Timeless.css` without errors.
- Atomic union-expanded selectors, specificity, at-rule context and
  declarations form the same multiset before and after (with the four old
  hoverbox lists mapped to the two hook classes for the final comparison).
- 529 unique declaration strings before and after; 0 missing, 0 added.
  Declaration items per atomic selector are 3,953 before/after for safe CSS
  and 3,463 before/after for hook-mapped final CSS. Rule-body declaration
  items rise by 2 only because family 5 splits the gallery selector into its
  own rule.
- Order check by longest common subsequence: only two moves exist. The gallery
  rule moves after the higher-specificity inner-media rule. The clamp rule
  moves earlier inside the same media block and crosses no conflicting
  property on the same element. All other rules keep their order.
- Patch application: `01` applied to `source/Timeless.css` equals
  `Timeless.safe.css`; `02` applied next equals `Timeless.css`; the combined
  patch equals `Timeless.css`. Recorded in
  `verification/patch-apply.txt`.

## Unverified items and pages to check

Nothing below was fetched or rendered from poe2wiki because its anti-bot
challenge returned HTTP 403. These are page checks, not commands to run.

1. **Live CSS base:** `MediaWiki:Timeless.css` must still match
   `source/Timeless.css` (3,401 lines, 86,700 bytes, hash above).
2. **Required hoverbox emitters (before patch 02):**
   - `Module:Item link` (large branch around indexed lines 142-147),
     `Module:Passive skill link` (around 255-260), `Module:Skill link` (around
     334-339), plus their `/sandbox` pages, `Template:Item link`,
     `Template:Passive skill link`, `Template:Skill link`.
   - Wiki source search for every emitter of `c-item-hoverbox--large`,
     `c-passive-hoverbox--large`, `c-skill-hoverbox--large` (templates,
     modules, user JS, gadgets).
   - Error paths in the link modules; cached HTML and job queue on pages that
     use large hoverboxes.
3. **Site CSS, JS and gadgets:** `MediaWiki:Common.css`,
   `MediaWiki:Common.js`, `MediaWiki:Timeless.js`,
   `MediaWiki:Gadgets-definition` and gadget pages. Check for any `p2w-`
   prefix use, any JS that adds or removes large hoverbox classes, table
   spans, or infocard classes, and any competing rules named in the family
   reports.
4. **Not-ready infocard cleanup:** `Module:Infocard`,
   `Module:Infocard/sandbox`, `Template:Infocard`, `Template:Infocard/doc`,
   `Module:Keyword`, `Template:Keyword infobox`, `Module:Data_tables`,
   `Module:Passive_skill`; `Special:WhatLinksHere/Template:Infocard` and
   rendered keyword infocard pages for legacy/cached markup without
   `info-card--description`; competing `.info-card__body` rules between
   specificity `(0,3,0)` and `(0,13,0)`. Edge cases: empty `.left`/`.right`
   wrappers, wrapper order, `:only-child` behavior, branch 2 where the block's
   only element child has `tc -normal`.
5. **Not-ready sticky hook:** `Module:Item table` source around indexed lines
   2102-2126 and the whole table builder for every `colspan`/`rowspan`;
   `Template:Item table` and related item/gem table templates; every emitter
   of `item-table` via `insource:"item-table"`; error paths; scripts that add
   spans; rules on first-column cells with specificity between `(1,5,5)` and
   `(1,7,11)` in Common.css or gadgets.
6. **Not-ready table hook:** `Special:Version` (MediaWiki and Cargo versions),
   templates using Cargo query tables, every emitter of `.item-table`,
   `.guide-table`, `.quest-table`, `.responsive-table`, raw wikitext tables
   using the seven classes, and Common.css/JS/gadget `p2w-` checks.
7. **Not-applied scroll hook:** find the emitter of `.content-table`,
   `.c-responsive-table`, `.c-responsive-table__scroll` and
   `.content-table-wrapper.overflowed`. Candidate pages are `Module:Item
   table`, `Module:Modifier table`, `Module:Skill`, `Module:Passive skill
   table`, `Module:Util`, or a `Template:Content table` if it exists. None is
   confirmed.
8. **Browser and visual spot checks (no browser in this environment):**
   - Target browsers already need native nesting for the live file (Chrome
     120+, Firefox 117+, Safari 17.2+ per MDN/caniuse; not tested here).
     Check the F6 rule `:is( & > tr, & > * > tr )` on a page with a
     `.mw-datatable`, a normal `.wikitable` page, a page with
     `.content-table` / `.c-responsive-table`, and `Special:RecentChanges`
     (RCFilters filter buttons).
   - Family 4: `Special:Search` with and without drilldown filters; an edit
     page for form controls.
   - Family 5: `Special:Version` for MediaWiki version and legacy media DOM
     setting; pages with a normal thumb, a missing/error thumb, traditional
     and slideshow galleries at widths up to 850px.
   - Family 2/3: pages with large item, passive and skill hoverboxes and
     top-level tables at 1100px and wider, 740-1099px, and 740px and narrower;
     a nested table; `.quest-table` and `.navbox` tables.
9. **DOM assumptions taken from selector and indexed source, not live HTML:**
   - HTML parsing inserts `tbody` around table rows; the old selectors rely on
     it.
   - The hoverbox root is the `<span>` with the old `--large` class and the
     new hook class; the module edits come from indexed search snippets, not
     fetched live pages.
   - Info-card header uses sibling `.left`, `.middle`, `.right` wrappers in
     that order; only relevant to the gated cleanup.

## What is needed from you

Nothing needs to be run. If you can open the live wiki pages listed above (or
share their source), the module edits and not-ready hooks can move from
conditional designs to verified patches. The safe CSS-only patch is ready now;
the hook CSS patch needs the three module edits and coverage checks first.
