# Family 1 — template/module changes (conditional; wiki pages not readable here)

## Status

- Needed page to inspect/change: **`Module:Infocard`** (test with `Module:Infocard/sandbox`).
  - `Template:Infocard` is a thin wrapper that calls `Module:Infocard`.
  - `Module:Keyword` (`_keyword_infobox`), `Module:Data_tables`, and `Module:Passive_skill` call `Module:Infocard.main` directly (`h.infocard(...)`).
  - Therefore the condition must be implemented once in `Module:Infocard`, not in the template or individual callers.
- Raw source of `Module:Infocard` and `Template:Infocard` could not be read from this cloud: `?action=raw` and `api.php` returned HTTP 403. Only search-result snippets of `Template:Infocard/doc` and `Module:Keyword` were available. Do not apply the snippet below blindly; adapt names to the real module code after checking it.
- The current CSS comment ("Keep the second selector for legacy infocards and cached markup") implies the modern template path already puts `info-card--description` on the root `.info-card` element. If so, **no template edit is required for new renderings**; the only remaining action is verification (see `report.md` section D) before any CSS cleanup. If the class is not emitted, apply the conditional change below.

## Condition to implement

Add the existing modifier class `info-card--description` to the root element that already has class `info-card` if and only if the rendered card has the standard structure and matches the legacy selector condition:

1. Structure: root `.info-card` > direct child `.info-card__card` > direct child `.info-card__body`; the body's immediately preceding sibling is the `.info-card__header`.
2. Header: `.info-card__header` has direct children `.left` (empty), `.middle` (with a direct child `.subheading`), and `.right` (empty). `.left` must be immediately followed by `.middle`. (Selector 2 only requires `.right` to be a direct empty child; in the rendered markup order is left, middle, right.)
3. Body: the body has exactly one element child, and it is `.block`; and either:
   - that `.block` has both class tokens `tc` and `-normal` (for example `1class = 'tc -normal'`, as set by `Module:Keyword`); or
   - that `.block` has exactly one element child and it has both class tokens `tc` and `-normal`.

No new `p2w-*` class is proposed: `info-card--description` already exists in `Timeless.css` as the short selector for this rule, so reusing it avoids duplicate hooks and a second naming scheme.

## Exact HTML change

- Before: `<... class="info-card ...">` (root; tag name not changed).
- After (only when the condition above holds): `<... class="info-card info-card--description ...">`.
- Header, card, body and block markup, classes, order and content stay exactly as they are. Do not add classes to `Template:Infocard` output or to `Module:Keyword` separately.

## Conditional Lua shape (replace placeholder names with the module's own variables/builders)

The real module code was not available. The edit belongs where `Module:Infocard` creates the root `.info-card` element and after it has decided which header parts and blocks are emitted:

```lua
-- CONDITIONAL SHAPE ONLY — wire to Module:Infocard's actual header/body/block builders.
-- The DOM condition is evaluated on what is actually emitted, not only on raw arguments.
local emit_description_class =
    header_has_empty_left
    and header_has_empty_right
    and middle_has_direct_subheading
    and body_has_exactly_one_block
    and (
        block_has_class_token_tc_and_normal
        or block_only_element_child_has_class_token_tc_and_normal
    )

if emit_description_class then
    root:addClass('info-card--description')
end
```

Caveats that prevent a naive argument-only check from being exactly equivalent to selector 2:
- `headerleft`/`headerright` may be non-blank wikitext that renders to nothing (template returning empty, comment-only, stripped whitespace); the DOM wrapper is then `:empty` and selector 2 matches. Check the rendered/trimmed value, not only the raw argument. Comments are ignored by `:empty`; text/whitespace nodes are not (subject to browser support for the Selectors 4 whitespace change).
- `Module:Arguments` trims arguments by default; verify whether blank values become `nil` and whether `Module:Infocard` skips creating `.left`/`.right` or `.block` elements for them. If wrappers are omitted when empty, selector 2 does not match those cards at all; do not emit the class for them unless selector 1 is also intended to match them (it is not, until the legacy selector is removed).
- Branch 2 (block's only element child has `tc -normal`) depends on how the block's wikitext is parsed into DOM (for example a single `{{c|normal|...}}` span with no other element children). Lua argument data cannot reliably tell this. If `Module:Infocard` cannot determine it, emit the hook only when branch 1 is certain and **keep the legacy selector** in CSS for branch 2 (and for cached/legacy markup). Removing the legacy selector without covering branch 2 would be a regression.

## Migration order

1. Check `Module:Infocard` (blocked page) and confirm the current class emission and DOM output. If needed, add the class in `Module:Infocard/sandbox`, test with template test cases, then publish `Module:Infocard`.
2. Deploy the module change alone while `Timeless.css` is unchanged. Adding the class has no rendered effect because both selectors are already in the rule; this step is zero-regression.
3. Confirm pages transcluding `Template:Infocard`/`Module:Infocard` re-render with the class (MediaWiki invalidates their parser cache when the module changes) and that no hand-written/cached legacy infocards remain outside the module path.
4. Only after that, apply `future-after-cache-purge.patch` to remove the legacy selector. Check `MediaWiki:Common.css` and gadgets for competing `.info-card__body` rules between specificity (0,3,0) and (0,13,0) first (see report section D).
5. If any legacy/cached markup or branch-2 case cannot receive the class, do not apply the future patch; keep the legacy selector as it is today.
