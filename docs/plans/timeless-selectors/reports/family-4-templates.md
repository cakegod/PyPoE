# Family 4 template, module and skin edits

None.

Both Family 4 changes are CSS-only native-nesting rewrites:

1. `#mw-content-text` wraps the existing three search-form focus selectors.
2. `.mw-body` wraps the existing form-control baseline selectors.

They rely only on markup that already exists (MediaWiki core, OOUI, WikiEditor,
RCFilters, drilldown filters). No new class, data attribute, skin markup,
template or Scribunto module edit is needed.

If a future option adds a `p2w-*` hook for form controls, it cannot come from a
wiki template or module for core/OOUI/WikiEditor controls: those elements are
emitted by MediaWiki core and extensions or created by their JavaScript. Such
a hook would need a core/extension or site-JS change and was not proposed here.

Unverified pages/places to check only if the rejected hook or specificity
options are revisited: `MediaWiki:Common.css`, `MediaWiki:Common.js`,
`MediaWiki:Timeless.js`, `MediaWiki:Gadgets-definition`, and the OOUI,
WikiEditor and RCFilters extension styles/source on the live wiki.
