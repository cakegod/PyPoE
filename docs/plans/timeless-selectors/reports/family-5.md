# Family 5 — Figures and media (`[ typeof ... ]` and section 10)

Work dir: `.cache/goose/timeless-simplify/work/family-5/`
Files: `Timeless.css` (modified copy), `timeless.patch` (unified diff), `templates.md`, `verify.mjs`, `verify.txt`, this report.

## A. Scope and coverage

Scope owned: `/* === 10. Images and galleries === */` (source lines 1770-1855) and **every** `[ typeof ... ]` selector in the file.

- `typeof` occurrences in selectors: **12**, all in section 10; **0** outside section 10 (checked with PostCSS + grep over the whole file).
- Rules examined: **17 source rule nodes** in section 10 (nested blocks counted; 15 flattened rule bodies, 18 resolved selector entries, 25 declarations), 4 occurrences of `figure:is( [ typeof~='mw:File/Thumb' ], [ typeof~='mw:File/Frame' ] )`, 2 `figure[ typeof~='mw:File/Thumb' ]` / `figure[ typeof~='mw:File/Frame' ]` branches.
- Rules changed: **3 source rule blocks** in **2 hunks** (lines 1784-1789, 1791-1794, 1842-1847):
  1. desktop grouped figure/figcaption/gallery rule (lines 1784-1789),
  2. desktop figure inner-media rule (line 1791),
  3. mobile figure `> img` rule (line 1842).
- Resolved selectors rewritten via nesting: **4** (plus the gallery `.thumb` rule moved without changing its selector). No declaration value changed.
- Simplification totals in section 10:
  - `figure:is( [ typeof~='mw:File/Thumb' ], [ typeof~='mw:File/Frame' ] )`: **4 → 2** occurrences (the 3 desktop uses collapse to 1; mobile block keeps 1).
  - `typeof` attribute occurrences in selector text: **12 → 8**.
  - mobile `> :is( a, span ):first-child` chain: **2 → 1** occurrences.
  - file size **86,694 → 86,639 chars** (−55); `wc -l` lines 3,401 → 3,407 (+6, nesting wrappers only).
  - flattened family-5 rule bodies: **15 → 16** (one rule split into two); resolved selector entries: **18 → 18** in section 10; whole file flattened rule bodies **530 → 531**, selector entries **761 → 761**; **0** entries lost or changed in context, resolved selector, specificity, or declarations (`verify.txt`).
- Rules left unchanged: **14** source blocks (simple or not safely shortenable; reasons in B).
- Out of scope and untouched:
  - `.mw-broken-media` rules inside the item/passive/skill hoverbox tables: line 2080 (`> tbody > tr > td > .hoverbox > .hoverbox__activator:has( > :is( span, .passive-icon-container ) .mw-broken-media )`), line 2154 (`> tbody > tr > td:first-child .passive-icon-container .mw-broken-media`), line 2162 (`&:has( > tbody > tr > td:first-child .passive-icon-container .mw-broken-media )`) — family 2 owns these.
  - `#mw-content .mw-parser-output > :is( .info-card, figure, #toc )` (mobile float clearing, section 08, line 1498): contains `figure` but is not a `typeof`/media selector; left for family 1/6.
- New hooks/classes: **none**. No `p2w-*` attribute is proposed in this family (why: see B/D and `templates.md`).

## B. Current selectors, DOM matched, replacements

### DOM facts used (MediaWiki core source, checked online)

Checked against Wikimedia `mediawiki` master (1.47-dev); the deployed poe2wiki version was not checked (see D). These facts explain what the selectors target; the patch is CSS-only and its equivalence proof does not depend on them.

- `Linker::makeThumbLink2()` wraps thumb/frame output in
  `<figure class="..." typeof="mw:File/Thumb">` or `typeof="mw:File/Frame"`; an error adds the `mw:Error` token (`typeof="mw:Error mw:File/Thumb"` or `"mw:Error mw:File/Frame"`). It appends a direct child `<figcaption>`.
- Thumb/frame content comes from `ThumbnailImage::toHtml()` and `MediaTransformOutput::linkWrap()`:
  - `<a href="...">` when there is a link; normal description link has `class="mw-file-description"`; `link=` custom links have no such class; no link gives `<span>`.
  - normal media child is `<img class="mw-file-element">`; broken media is `<span class="mw-file-element mw-broken-media" data-width data-height>` inside an `<a>` (from `makeBrokenImageLinkObj()`; no `mw-file-description`, may be `.new`/`.mw-redirect`).
  - Parsoid/core test fixtures (`tests/parser/media.txt`) include `<figure typeof="mw:Error mw:File/Thumb"><a ... class="mw-file-description"><span class="mw-file-element mw-broken-media">...` — so an error Thumb can have `a.mw-file-description` and `mw:Error` at the same time.
- `mediawiki.page.media.js` adds `.mw-file-magnify` or resizes broken spans at runtime; core skinning `content.media-screen.less` draws the magnify icon on `> .mw-file-description::after` / `> .mw-file-magnify::after`. Timeless.css line 1796 inverts that pseudo-element for LTR non-error Thumbs.
- Galleries: `TraditionalImageGallery` emits `<ul class="gallery mw-gallery-traditional">` with `<li class="gallerybox"><div class="thumb">...`; slideshow adds the `mw-gallery-slideshow` class and JS adds `.slideshow-current` / `.mw-gallery-slideshow-buttons` (OOUI icons). Gallery items use `<span typeof="mw:File">` (error: `mw:Error mw:File`), not `figure[typeof~=mw:File/Thumb|Frame]`.
- Legacy media DOM: `div.thumbinner`, `.thumbinner .thumbimage`, `.thumbborder` (may still exist with `$wgParserEnableLegacyMediaDOM` or in cached HTML).

### Changed rules

**1. Desktop figure/figcaption + gallery + figure inner-media (source lines 1784-1794, 2 rules → 1 nested figure block + 1 gallery rule).**

Current selectors:
1. `figure:is( [ typeof~='mw:File/Thumb' ], [ typeof~='mw:File/Frame' ] )`
2. `figure:is( [ typeof~='mw:File/Thumb' ], [ typeof~='mw:File/Frame' ] ) > figcaption`
3. `.mw-body :is( .mw-gallery-traditional, .mw-gallery-slideshow ) .gallerybox > .thumb`
4. `figure:is( [ typeof~='mw:File/Thumb' ], [ typeof~='mw:File/Frame' ] ) > :is( a, span ):first-child > :first-child:not( .mw-broken-media )`

Matches / intent:
- 1: the thumb/frame `<figure>` itself (including Error variants, since the token is still present) — sets outer border/background.
- 2: its direct `<figcaption>` — same outer border/background.
- 3: gallery item thumbnail box (`<div class="thumb">` direct child of `<li class="gallerybox">`) in `.mw-body`, for traditional and slideshow galleries — gives it the same frame border/background.
- 4: the media element inside the first child wrapper (`<a>` or `<span>`) of a thumb/frame figure, unless that media element is `.mw-broken-media` (normal `<img class="mw-file-element">`, broken `<span class="mw-file-element mw-broken-media">`) — sets the field border/background.

Replacement (CSS-only; no emitter):
- Resolved selectors 1, 2, 4 are kept exactly; the repeated parent prefix is nested under one `figure:is(...)` block:
  - `figure:is(...)` → parent rule; `figure:is(...) > figcaption` → `&, > figcaption` list inside it; `figure:is(...) > :is( a, span ):first-child > :first-child:not( .mw-broken-media )` → `> :is( a, span ):first-child > :first-child:not( .mw-broken-media )` nested inside it.
- Gallery selector 3 moves to its own rule immediately after the figure block (before line 1796). Text unchanged.
- Declarations unchanged: figure/figcaption border `var( --wiki-line )`, background `var( --wiki-surface-raised )`; inner media border `var( --wiki-line )`, background `var( --wiki-field )`; gallery thumb border `var( --wiki-line )`, background `var( --wiki-surface-raised )`.

**2. Mobile figure content (source lines 1835-1847).**

Current selectors:
- `#mw-content .mw-parser-output figure:is( [ typeof~='mw:File/Thumb' ], [ typeof~='mw:File/Frame' ] ) > :is( a, span ):first-child` — `display: block; box-sizing: border-box; padding: ...`
- `#mw-content .mw-parser-output figure:is( [ typeof~='mw:File/Thumb' ], [ typeof~='mw:File/Frame' ] ) > :is( a, span ):first-child > img` — `box-sizing: border-box; max-width: 100%; height: auto; margin: 0`

Matches / intent: at `max-width: 850px`, the wrapper around a figure's media becomes a block with padding, and the `<img>` inside it is constrained to 100% width.

Replacement (CSS-only): keep the wrapper rule; nest the image rule inside it as `> img`. The resolved selector is exactly the old second selector (same specificity, same position after the parent rule, before `> figcaption`).

### Unchanged rules (14 source blocks)

- `.mw-body .mw-gallery-slideshow` (line 1772): already simple; `.mw-body` adds scope/specificity (0,2,0) and cannot be dropped.
- `.mw-gallery-slideshow > .gallerybox` and nested `> .thumb` (1776-1780): minimal, already nested.
- `.mw-content-ltr figure[ typeof~='mw:File/Thumb' ]:not( [ typeof~='mw:Error' ] ) > a.mw-file-description::after` (1796, ranked #11/#29): kept. `:not([typeof~='mw:Error'])` is required (error Thumbs can have `a.mw-file-description`, and the Parsoid error fixture confirms it); `.mw-file-description` is required (custom `link=` anchors have no class and no magnify icon); replacing `[typeof~='mw:File/Thumb']:not([typeof~='mw:Error'])` with `[typeof='mw:File/Thumb']` is not equivalent if any other `typeof` token is present and drops specificity from (0,4,3) to (0,3,3); moving it into the figure block changes specificity/context.
- Gallery rules (1800, 1804, 1808: `.slideshow-current`, `.mw-gallery-slideshow-buttons`, `.oo-ui-iconElement-icon`): simple classes from core gallery JS/CSS; no repetition; no shorter exact form.
- Legacy thumbnail rules (1813, 1820: `.thumbinner`, `.thumbinner .thumbimage, .thumbborder`): retained for legacy media DOM/cached HTML; no shorter equivalent preserving both selectors/specificity.
- Mobile `#mw-content .mw-parser-output :is( .thumb, .thumbinner, figure[ typeof~='mw:File/Thumb' ], figure[ typeof~='mw:File/Frame' ] )` (1827-1831): kept. Rewriting the figure branches as `figure:is(...)` is 1 char longer (68 → 69 chars), adds nested `:is()`, same specificity/match set; splitting `.thumb`/`.thumbinner` out of the `:is()` would lower their specificity from (1,2,1) to (1,1,0) because `:is()` takes its most specific argument (the figure branch) — rejected.
- Mobile `> :is( a, span ):first-child` wrapper rule, `> figcaption` rule (1836-1840, 1849-1851): already minimal; unchanged.
- `.mw-broken-media` hoverbox rules (2080, 2154, 2162) and the section-08 `:is( .info-card, figure, #toc )` rule: out of scope.

## C. Zero-regression argument

1. **Nesting is semantics-preserving.** Checked with `postcss` 8 + `postcss-nesting` 14.0.3 flattening (native CSS Nesting spec):
   - `&` → `figure:is( [ typeof~='mw:File/Thumb' ], [ typeof~='mw:File/Frame' ] )`.
   - `> figcaption` → `figure:is(...) > figcaption`.
   - `> :is( a, span ):first-child > :first-child:not( .mw-broken-media )` → `figure:is(...) > :is( a, span ):first-child > :first-child:not( .mw-broken-media )`.
   - mobile nested `> img` → `#mw-content .mw-parser-output figure:is(...) > :is( a, span ):first-child > img`.
   Flattened canonical entries (context + resolved selector + specificity + declarations) are identical before/after: **0 missing, 0 added** out of 761 selector entries (`verify.txt`).
2. **Specificity is identical for every resolved selector.** Affected values: figure (0,1,1); figure > figcaption (0,1,2); figure inner media (0,4,2); gallery thumb (0,4,0); C after pseudo (0,4,3); mobile outer list (1,2,1); mobile wrapper (1,3,2); mobile img (1,3,3); mobile figcaption (1,2,2). All match the originals computed by `specificity`.
3. **Only order change: gallery `.thumb` vs figure inner-media.** Before: gallery rule → inner-media rule. After: inner-media rule → gallery rule; all other rules keep their relative order. Proof for every DOM: if an element matches only one, order is irrelevant. If it matches both, the inner-media selector has specificity (0,4,2), strictly greater than gallery (0,4,0), same origin/importance, so the inner-media declarations win in both orders (border-color value is identical; background differs and inner-media wins in both). No `!important` is involved. This holds even for contrived markup, not just MediaWiki core markup.
4. **Mobile nesting keeps order and matches.** Parent rule declarations are emitted before the nested `> img` rule, which is before `> figcaption` — the same resolved order as before; specificity and declarations are unchanged; DOM assumptions are not needed for this equality (the resolved selectors themselves are unchanged).
5. **Declarations and formatting preserved.** Every property/value/`!important` is unchanged; only nesting braces and indentation were added. Diff is 2 hunks in section 10; tabs, single quotes, spaces inside parentheses, comments, and section order are preserved.
6. **No DOM-state change.** No new attributes/classes/JS; `:hover`, `:focus`, error states, broken media, lazy JS-added `.mw-file-magnify`/`.slideshow-current` and legacy markup are handled by the same resolved selectors as before. No `@media` condition changed.

## D. Unverified / live checks

- Live poe2wiki was not fetched (bot challenge). Rendered pages were not viewed; the result is proved at the selector/specificity/cascade level, not by pixel inspection.
- Checked MediaWiki core source online at `wikimedia/mediawiki` master (1.47-dev), not the exact poe2wiki version. Relevant live items: `Special:Version`; whether legacy media DOM is active (`$wgParserEnableLegacyMediaDOM`); whether extensions/Parsoid output differs on poe2wiki. Our changes keep all legacy and new-DOM branches untouched.
- Not attached/not checked live: `MediaWiki:Common.css`, `MediaWiki:Common.js`, `MediaWiki:Timeless.js`, `MediaWiki:Gadget-*.css/js`, `Special:Gadgets`. They can only affect cascade/selectors if they compete with the same resolved selectors, and the resolved selectors/specificity/order equivalence above holds regardless. They should be checked only if a future hook-based change is attempted.
- If a live spot-check is wanted later: a page with a normal thumb, one with a missing/error image thumb, and pages with `traditional` and `slideshow` galleries (and mobile width ≤ 850px).
- No template/module source was needed or read; `Template:Infocard` etc. are unrelated.

## E. Declaration/rule preservation and parse check

- `postcss` + `postcss-nesting` parse both files without errors (`verify.mjs`, output in `verify.txt`).
- Whole-file flattened selector entries: **761 → 761**; canonical key `(at-rule context, resolved selector, specificity, declarations)` diff: **missing 0, added 0**.
- Section 10 flattened selector entries: **18 → 18**; flattened family-5 rule bodies **15 → 16**, whole-file rule bodies **530 → 531**; declarations per resolved selector preserved exactly. Section 10 source declarations 25 → 27 only because the figure block's two declarations are written once for `&, > figcaption` (flattened back to the same 2 declarations on each selector), while the gallery rule carries the same 2 declarations separately.
- Only order difference: gallery `.thumb` (index 6) and figure inner-media (index 7) swapped (proved equivalent in C.3).
- CSS chars: 86,694 → 86,639 (−55); `wc -l` lines: 3,401 → 3,407 (+6); diff touches only the two hunks shown in `timeless.patch`.
- No rules lost, no declarations changed, no new attributes/classes added.
