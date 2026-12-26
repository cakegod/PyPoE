# Not-ready patches — do not apply with the main patch set

These patches are included only as concrete design artifacts. They are **not**
part of `Timeless.css`, `Timeless.safe.css`, or `patches/Timeless.css.patch`.
Each has unverified conditions; applying one without the checks can cause a
regression.

| Patch | Requires before use | Blocker |
| --- | --- | --- |
| `infocard-legacy-removal.patch` | `Module:Infocard` emits `info-card--description` for every card that matches the legacy selector; no legacy/cached markup remains; no competing `.info-card__body` rules in other stylesheets | Wiki pages blocked; DOM predicate edge cases unverified |
| `p2w-sticky-first.patch` | `Module:Item table` emits `p2w-sticky-first` for every matching `.item-table`; no other `.item-table` emitter; no JS changes spans; no competing rules between specificity `(1,5,5)` and `(1,7,11)` | Specificity drops from `(1,7,11)` to `(1,5,5)`; emitters unverified |
| `p2w-table.patch` | Every top-level `.wikitable`, `.mw-datatable`, `.cargoTable`, `.item-table`, `.guide-table`, `.quest-table`, `.responsive-table` table carries `p2w-table` | Raw wikitext tables and Cargo tables need core/extension changes; full wiki emitter audit unverified |

Read `../../template-changes.md` and the family reports before touching any of
these. They all apply on top of the combined `Timeless.css` (PostCSS parse
checks pass), but parse validity is not a zero-regression proof.

The optional `p2w-scroll` / `p2w-scroll-quest` hooks from family 6 are design
only; no patch is included.
