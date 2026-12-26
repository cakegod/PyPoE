# Family 6 — template / module / skin edits

**None required.** Every change in `timeless.patch` is a CSS-only exact rewrite (selector union factoring or nesting under a single-selector parent) with identical matching set, specificity and declaration order. No new class or data attribute is needed, and therefore there is no family-6 addition to the shared attribute naming scheme (the parent plan can keep its `p2w-*` namespace for other families).

## Optional hook candidates (not applied; require live source verification)

| Proposed hook | Emitter needed and where the change would go | Exact condition and HTML change | Why it is not in this patch |
|---|---|---|---|
| `p2w-scroll` on `.content-table` / `.c-responsive-table__scroll` wrappers | The template or Scribunto module that emits `content-table`, `c-responsive-table` and `c-responsive-table__scroll`. Not present in the attached CSS. Candidate pages to inspect live: `Module:Item table`, `Module:Modifier table`, `Module:Skill`, `Module:Passive skill table`, `Module:Util`, or a `Template:Content table` if one exists (confirm with wiki insource search for `content-table` / `c-responsive-table`). If the emitter is Lua using `mw.html`, the change would be `wrapper:addClass('p2w-scroll')`; in a template it would be an added class in the wrapper `class="…"`. | Add `p2w-scroll` to a `.content-table` element when it has a direct child table without `.quest-table` or a direct child `.c-responsive-table`; add it to `.c-responsive-table__scroll` when it has a direct child table. Add `p2w-scroll-quest` to `.content-table` when it has a direct child `table.quest-table`, for the narrow-screen rule under `@media screen and ( width < 45em )`. Replacing selectors would be e.g. `.content-table.p2w-scroll` inside the same `#mw-content .mw-parser-output` parent for the main rule, and `.content-table.p2w-scroll-quest` under the narrow media query; the `.c-responsive-table__scroll:has(> table)` half would need a matching class/pseudo combination. | Emitter page is unverified; current `:has()` selectors have higher specificity than a single added class (e.g. `(1,3,1)` vs `(1,3,0)` or `(1,2,0)`), so zero-regression also needs a specificity proof or keeping the old selector; old cached pages would lack `p2w-scroll` until purged. The CSS-only rewrite R5 already simplifies the main selector without a template edit. |

No other F6 complex selector has a wiki-template-editable static emitter:

- `#personal:has( #pt-login )`, `#mw-content-block:has( > #mw-related-navigation )`, `#footer-copyrightico:has( img[ src='' ] )` come from Timeless skin PHP (not wiki pages).
- Heading `&:is( :target, :has( > .mw-headline:target ) )` comes from MediaWiki core parser output; `:target` is dynamic.
- `.wikiEditor-toolbar-dialog:has( > #wikieditor-toolbar-link-dialog )` comes from WikiEditor extension JS.
- `.client-js .sortable:not( .jquery-tablesorter ) …`, `.jquery-tablesorter …`, RCFilters/OOUI button states and `:hover`/`:focus-visible` row rules are runtime JS/DOM or dynamic pseudo-class states.
- `.page-Path_of_Exile_2_Wiki .mw-parser-output > p:first-child:has( > br:only-child )` and `.content-table:has( > table.quest-table )` are already short; the main-page one depends on the main page's first paragraph, and the quest one shares the unverified `.content-table` emitter above.

## Pages/sources to check if the parent wants to pursue optional hooks later

- `MediaWiki:Common.css`, `MediaWiki:Timeless.js`, `MediaWiki:Common.js`, site gadget definitions (collision checks for `p2w-*` and competing rules).
- The `.content-table` / `.c-responsive-table` / `.c-responsive-table__scroll` / `.content-table-wrapper` emitter template/module (unknown; locate by insource search on poe2wiki; indexed snippets are not proof of which page emits these classes).
- `Module:Item/core` (`random-modifier-stats` table; indexed web snippet only), `Module:Item table`, `Module:Modifier table` (for cross-family verification; not edited here).
- No command is needed from Fábio; these are live-page checks only.
