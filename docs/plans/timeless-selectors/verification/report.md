# Verification report — Timeless.css selector patch set

Date: 2026-12-26. This report records the checks actually run in this
environment. No live wiki page or browser render was available.

## Inputs and hashes

| File | Size | SHA-256 |
| --- | --- | --- |
| `source/Timeless.css` (attached live file) | 3,401 lines, 86,694 chars, 86,700 bytes | `2b58650d1e535815ed61bb931adecff0a0944e7d5540c968bfbda8e8157dd5f4` |
| `Timeless.safe.css` (patch 01 applied) | 3,399 lines, 85,523 chars, 85,529 bytes | `87f8106535a047d65caeaf664614522c8df3798964380e86e54b250e3070dbe2` |
| `Timeless.css` (patch 01 + 02 applied) | 3,399 lines, 85,357 chars, 85,363 bytes | `16f65dfcf676f3b87f0d89f3a488b601961d3d29a4db8fe95feeea267e82cc6c` |

The original file hash matches the attached document identifier.

Patch hashes:

- `patches/01-timeless-css-only.patch`: `b719cdc9e8912875f12416b396b5dd63a0b58b45e9a0791f318cadb8c1b715ce`
- `patches/02-timeless-hoverbox-hooks.patch`: `5d68a1b45a1d14a8cd70fa5ad8863d367969f053d0c780b455f571db8a0010b8`
- `patches/Timeless.css.patch`: `b9fb7387350cfa6da4305100b1e2b870e441c12b768d350d81e67d7aa076fa8c`

Patch application tests and hashes are in `patch-apply.txt`.

## Tools and method

The verification used the pinned tools in `verification/package.json`:
PostCSS 8.5.35, postcss-nesting 14.0.3, postcss-selector-parser 7.2.1 and
specificity 1.0.0. Node modules are not committed. Nobody needs to run these
commands for the patch to be useful; the scripts and recorded outputs are
evidence only.

Commands run from `docs/plans/timeless-selectors/`:

```sh
node verification/verify.mjs source/Timeless.css Timeless.safe.css --json verification/safe.json
node verification/verify.mjs source/Timeless.css Timeless.css --map-hooks --json verification/hooks.json
node verification/verify.mjs source/Timeless.css Timeless.safe.css --order
node verification/verify.mjs source/Timeless.css Timeless.css --map-hooks --order
node verification/parse-check.mjs <not-ready variants>
```

Method:

1. Parse both CSS files with PostCSS and flatten native nesting with
   postcss-nesting (the browser rule: `&` resolves to the parent selector
   wrapped in `:is()` when needed). A parse error fails the run.
2. Walk every rule that has declarations. Record the at-rule context, resolved
   selectors, declarations in order, and `!important` flags.
3. Canonicalize the at-rule context: nested media conditions are joined as a
   sorted set of tokens, so `@media screen` plus nested
   `@media ( min-width: 1100px )` equals
   `@media screen and ( min-width: 1100px )`.
4. Expand `:is()` alternatives and `:has()` argument lists into atomic union
   branches. Do not expand inside `:not()`. This turns
   `:is(A, B) > C` into `A > C` plus `B > C`, and
   `:has(> A, > B)` into `:has(> A)` plus `:has(> B)`. Class order inside a
   compound is canonicalized because it does not change matching.
5. Compute specificity on the resolved selector before union expansion, so
   `:is()` and `:has()` keep their maximum-argument specificity.
6. Compare multisets of `(context, atomic selector, specificity, declarations)`
   and `(context, declarations)`. Compare the set of unique declaration
   strings. For the final CSS, first map the four old large-hoverbox `:is()`
   lists in the before file to `p2w-hoverbox-large` or
   `p2w-hoverbox-large-ip`; this is the claimed replacement and has equal
   specificity.
7. Compute a longest common subsequence (LCS) of the ordered atomic entries to
   find rule moves.

## Results

| Check | Safe CSS (`Timeless.safe.css`) | Final CSS (`Timeless.css`) |
| --- | --- | --- |
| PostCSS parse + nest flatten | OK | OK |
| Rule bodies with declarations | 530 → 531 | 530 → 531 |
| Resolved selector entries | 761 → 755 | 761 → 755 |
| Expanded atomic selector entries | 1,943 → 1,943 | 1,719 → 1,719 |
| Declaration items per rule body | 1,184 → 1,186 | 1,184 → 1,186 |
| Declaration items per atomic selector | 3,953 → 3,953 | 3,463 → 3,463 |
| Unique declaration strings | 529 → 529 | 529 → 529 |
| Atomic selector + specificity + declaration multiset | Equal | Equal |
| Atomic selector + specificity multiset | Equal | Equal |
| Context + declaration multiset per atom | Equal | Equal |
| Context + declaration multiset per rule body | 1 key changes count 1 → 2 | 1 key changes count 1 → 2 |
| Unique declarations missing / added | 0 / 0 | 0 / 0 |

Why some counts differ without any rule loss:

- **Rule bodies 530 → 531 and declaration items per rule body 1,184 → 1,186.**
  Family 5 splits one source rule with three selectors (the `figure`, its
  `> figcaption`, and the gallery `.thumb` selector) into a nested figure rule
  plus a separate gallery rule. The gallery rule repeats the same two
  declarations (`border-color`, `background-color`) on the same selector. So
  one `(context, declarations)` key changes count from 1 to 2 and the two
  declarations appear one extra time per rule body. Per resolved/atomic
  selector, declarations stay equal.
- **Resolved selector entries 761 → 755.** Family 6 merges three selector
  branch pairs with `:is()` or `&` (three fewer branch pairs = six fewer
  resolved entries). Atomic expanded entries stay equal.
- **Atomic entries 1,943 (safe) vs 1,719 (hook-mapped final).** This is an
  artifact of the before-side hook mapping. The old `:is(3 classes)` and
  `:is(2 classes)` lists in the before file were expanded to 3 or 2 atomic
  entries each; mapping them to one hook class collapses those lists before
  expansion. Both sides of the final comparison have 1,719 entries.

### Order check (LCS)

- `Timeless.safe.css`: 1,943 before and after, LCS 1,899, 44 moved-after
  entries. 2 are the gallery `.thumb` selectors. 42 are the clamp rule entries
  (7 table types × 3 large-hoverbox types × `thead`/`tbody`).
- `Timeless.css` (hooks): 1,719 before and after, LCS 1,703, 16 moved-after
  entries. 2 are the gallery `.thumb` selectors. 14 are the clamp rule entries
  (7 table types × 1 hook class × `thead`/`tbody`).

No other rule changes order. The two moves are safe:

1. **Gallery `.thumb` moves after the figure inner-media rule.** The gallery
   selector has specificity `(0,4,0)`. The inner-media selector has `(0,4,2)`.
   When an element matches both, the inner-media rule wins in both orders.
   Border color is the same; background differs, and the inner-media value wins
   in both orders. No `!important` is involved.
2. **Clamp rule moves earlier, inside the `&:has(...)` rule's
   `@media ( width < 1100px )` block.** It crosses rules that set `width` on
   the table (different element) or `text-align`/`vertical-align` (different
   property). It does not cross a rule that sets `width` on the same
   first-column cells. Later phone rules (`25%`, `40%`) stay after it with the
   same specificity and relative order.

## Parser check for not-ready variants

`verification/not-ready-parse.txt` records:

- `infocard.css`: PostCSS parse + nest flatten OK
- `sticky.css`: PostCSS parse + nest flatten OK
- `table.css`: PostCSS parse + nest flatten OK

These variants are intentionally not part of the combined semantic check.
Their selectors differ by design and still need the live checks in
`template-changes.md`. A successful parse is not a zero-regression proof.

## What this verification does not prove

- It does not render the wiki. No browser was available, and poe2wiki blocked
  page fetches with its anti-bot challenge.
- It does not read `MediaWiki:Common.css`, `MediaWiki:Common.js`,
  `MediaWiki:Timeless.js` or gadgets.
- It does not prove live module behavior or class emission; the hook patch
  needs the module edits and coverage checks in `template-changes.md`.
- Browser support for the F6 rewrite `:is( & > tr, & > * > tr )` inside native
  nesting was not rendered. The CSS Nesting specification permits the nesting
  selector inside functional pseudo-classes, PostCSS flattens it to the two
  original selectors, and the live file already requires native nesting,
  `:is()` and `:has()`. A browser spot check is still listed as unverified.
