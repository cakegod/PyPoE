# Family 3 — template, module and skin changes

## Applied patch

**None required.** The applied change is a CSS-only rewrite that keeps the original
top-level table type list once and nests the four other rules under it. It needs no
template, module, or skin edit and can be deployed alone with zero regressions.

## Optional hook `p2w-table` (designed but NOT applied)

This is conditional on making every qualifying top-level table emit the class. It cannot
be completed from the attached CSS alone because raw wikitext tables are parsed by
MediaWiki core and Cargo tables are emitted by the Cargo extension. Do not switch the CSS
to this hook until every step below is verified on the wiki.

### CSS after the hook exists

Replace only the single remaining list selector in the outer rule (new line 1969):

```css
/* before */
#mw-content .mw-parser-output table:is( .wikitable, .cargoTable, .mw-datatable, .item-table, .guide-table, .quest-table, .responsive-table ):not( table table ) {

/* after */
#mw-content .mw-parser-output table.p2w-table:not( table table ) {
```

All nested rules and `@media` blocks stay as delivered; the nested variants inherit the
shortened outer selector. Specificity is unchanged at (1,2,3) for the outer selector
because both the old `:is(...)` list and `.p2w-table` contribute one class-level selector.

### Exact HTML change

Add the class token `p2w-table` to the `<table>` start tag of every table that has any of:

- `wikitable`
- `cargoTable`
- `mw-datatable`
- `item-table`
- `guide-table`
- `quest-table`
- `responsive-table`

Example:

```html
<table class="wikitable sortable p2w-table">
```

Adding the token to nested tables too is harmless because the selector keeps
`:not( table table )`; alternatively emit it only for tables with no table ancestor.
The class must be on the `<table>` element itself, not on a wrapper `<div>`, because the
selectors target `table.p2w-table` and rely on the table's ancestor relationship for
`:not( table table )`.

### Where each class comes from (required edits and checks)

1. **`.wikitable` and `.mw-datatable` — raw wikitext / MediaWiki core.**
   Tables written directly on pages (`{| class="wikitable"`) and by templates/modules
   using wikitext table syntax are rendered by the MediaWiki parser. No template can add a
   class to every such table. A MediaWiki core parser/skin change is required to add
   `p2w-table` automatically, or every page must be edited. Check the installed MediaWiki
   version and whether an approved server-side hook exists. If neither is available, this
   hook cannot cover these tables and the old list must stay.
2. **`.cargoTable` — Cargo extension.**
   The class is emitted by Cargo's query table formats (for example templates calling
   `{{#cargo_query: ... |format=table}}`). A normal template wrapper cannot add attributes
   to Cargo's inner `<table>`; this needs Cargo extension support (a class option/config or
   extension change) or replacing Cargo's table output with a template-owned table that
   emits the class. Check the installed Cargo version and the templates using Cargo
   queries; exact template pages must be found on the wiki.
3. **`.item-table`, `.guide-table`, `.quest-table`, `.responsive-table` — poe2wiki
   templates and Scribunto modules.**
   The exact template and module pages are unknown here (the wiki is blocked by its bot
   challenge). Search template/module source for each class name and list every emitter.
   Typical edits:
   - Wikitext template table tag: `<table class="item-table p2w-table">` (add the token;
     keep existing classes and order otherwise).
   - Scribunto `mw.html`:
     ```lua
     local table = mw.html.create( 'table' )
         :addClass( 'item-table' )
         :addClass( 'p2w-table' )
     ```
     or, if an HTML string is assembled, add `p2w-table` as a token in its `class="..."`
     attribute.
   - Check for raw wikitext pages that use these classes directly (`insource:` search);
     templates/modules do not cover those pages.
4. **Cached pages.** MediaWiki serves cached HTML. After templates/modules start emitting
   `p2w-table`, pages whose cached HTML predates the change still lack the class until the
   page cache is purged/refreshed. Keep the old selector list in CSS until every affected
   page has been refreshed (or purge them through the normal cache workflow).

### Migration order (zero regressions at every step)

1. Deploy emitters first while `Timeless.css` still contains the old list (or the delivered
   consolidated version with the old list): MediaWiki core/Cargo support if available, then
   every template/module emitting the four custom classes, then handle raw wikitext tables.
2. Verify on the wiki that every table matching the old selector now has `p2w-table`:
   top-level `.wikitable`, `.cargoTable`, `.mw-datatable`, `.item-table`, `.guide-table`,
   `.quest-table`, `.responsive-table`, including cached pages and nested-table exclusion.
   Check that `p2w-table` is unused by existing CSS/JS/gadgets/templates (`MediaWiki:Common.css`,
   `MediaWiki:Common.js`, `MediaWiki:Timeless.js`, gadgets, template source search).
3. Only then replace the outer list with `table.p2w-table` in the single remaining place.
4. Rollback is one line: restore `table:is( .wikitable, .cargoTable, .mw-datatable, .item-table, .guide-table, .quest-table, .responsive-table ):not( table table )`.

Because steps 1–2 require server-side changes or a complete wiki-wide audit that cannot be
done or verified here, the delivered patch keeps the old list once and applies only the
CSS-only nesting rewrite.

### Pages and modules needed to check

- Installed MediaWiki version and table parser output (server-side; not a wiki page).
- Cargo extension version and templates using `{{#cargo_query:}}` (exact pages to be found
  on the wiki).
- Every template/module emitting `.item-table`, `.guide-table`, `.quest-table`,
  `.responsive-table` (exact page/module names to be found via wiki source search).
- `MediaWiki:Common.css`, `MediaWiki:Common.js`, `MediaWiki:Timeless.js`, and gadget
  definition pages for the `p2w-` prefix collision check.
- Wiki search for raw wikitext pages using any of the seven table classes.
