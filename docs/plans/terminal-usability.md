# Terminal usability review

**Historical review note.** Some numbers below came from local client caches,
offline test snapshots and terminal captures from this review; those artifacts
are not retained in this checkout. Treat the results as historical observations,
not reproducible repository data; the test commands remain current.

The baseline is `84a95a72` on `fix/survey`. The user-facing entry points are
`pypoe tui` and `pypoe tui table`. An editor should be able to find a resource,
inspect what will be saved and return to the same place. Network reads, local
writes and publication each require an explicit choice.

## How to check a change

- Run `pytest tests/unit/tui tests/integration/test_tui_cli.py tests/integration/test_wiki_editor.py`.
  Use offline fixtures and simulated network responses for publication, sign-in
  and downloads. No credentials or live edits are needed.
- Run the program in a terminal as well. Check focus, the current selection
  and the next available action at 144×40 and 120×36. Resize while a submenu,
  long item, confirmation or error is open. Check 102×30 and resize just below it.
- Check Wraeclast and Contrast, the Nerd Font and Unicode settings and
  `NO_COLOR=1`. A focused row and a selected row must remain distinguishable.
- For local latency, use the [browser benchmark](browser-performance.md#implementation-results)
  with the same build and workload on both revisions.

## Initial walk-through

In a real pseudo-terminal, `pypoe --offline tui` opened Browse, searched
Uniques for Widowhail, opened details, resized to 48×14, opened Actions
and exited cleanly. Textual captures also covered Home with and without
local files, Game data, Settings, Help, CLI reference, Wiki, copies, history,
advanced exports and the Fireball draft on PoE 2 `1.0.0.2.8`.

The walk-through exposed clipped source labels, repeated headings, unrelated
menu icons, unhelpful empty file prompts and crowded forms at short heights.
The original color assertion also failed in a monochrome terminal.

## Layout and navigation

- Shared height rules now apply when opening a dialog or resizing one.
  At 34×10 the CLI reference showed three lines of command choices instead
  of an empty frame. Settings kept the complete build at 34 columns and the
  language as well at 48. A 24-column stress check dropped the build whole.
- Browse, Help, Language and action menus have one title with the corresponding
  icon. The selected resource, source and key hints still have separate roles.
- A queued `draft passive` followed immediately by Enter used to lose its
  space and find nothing. The same key events now open the local passive
  draft form. A common list handler also routes paste and preserves Space
  for marking reviews. With no matches, Enter and Down leave the filter
  editable. Esc restores the starting row. The language picker opens on
  the active language, and a successful copy import selects the new file.
- Home and Wiki share topic shortcuts. Entering `draft passive` on Home
  opens the same form as Home → Export → Passive skills in one
  submission. Setting searches, including `language`, locate the matching
  Settings row; Enter opens its picker or action. Twelve searches were
  exercised at 34×10 and 80×24. Browse remains a
  quick picker. Leaving a browser returns to Home, and reopening Browse
  highlights the last resource category. A resource search keeps its
  query in the browser so Home is ready for the next task.

## Search and preview

- Keep one option per source entry and only render visible labels. Entries
  with identical text keep independent mouse targets. A narrower query
  that still selects the same record updates the count without starting a
  second read. A delayed response test covers both the count and pane height.
- A 110×35 typing trial with 5,110 real names alternated broad queries,
  `fireball`, `widowhail`, no matches and clearing the input. The first
  implementation kept the list at 27 rows as previews loaded. Previously
  the list jumped between 26 and 27 rows and a pending `fireball` could
  still show the count for `fireb`.
- In an exploratory five-pair offline benchmark (18 distinct rows per
  category), the median reopened gem, item and unique preview times
  changed from 44.5, 41.8 and 41.8 ms to 18.7, 17.4 and 17.5 ms.
  Reopened search p95 went from 84.7 to 92.3 ms on just 25 observations.
  This motivated a separate look at layout and broad queries. The preview
  cache only holds display data. Saving still runs a fresh local export.
- At 48×14 the Fireball detail view gained two content rows by removing
  a repeated heading and hiding the inactive search box. Tab or Esc brings
  back the query. A mixed search now names unavailable categories and
  offers retry. Enter during indexing shows a pending request, with Esc
  to cancel it and keep typing. The tests delay one group, retry a failed
  index and click individual duplicate names.

## Wiki export and review

- Run the pinned integration pair explicitly. The standard test selection
  skips these checks. Use `PYPOE_DATA_DIR=/path/to/1.0.0.2.8 pytest -m slow tests/integration/test_wiki_editor.py`.
  The tests now operate the visible folder, report and search controls.
  They compare saved Lua and JSON with the release output byte for byte,
  page through a module over 1 MiB and check that a partial comparison
  cannot be selected for publication.
- With a one-page offline test snapshot, the module review had 13 missing
  pages and 42 review notes. The table run had 1,837 proposed pages, 11
  errors and 21 review notes. The scope of the game cache and the wiki
  snapshot matters. These are fixture results, not live wiki statistics.
- On the original 34×10 Wiki screen, two of ten rows were visible and both
  started comparisons. All four actions now fit. At 48×14 all eight PoE 2
  draft topics fit, including modules and tables. From Wiki the first draft
  takes two Enters instead of six Downs and two Enters. An unfiltered
  comparison now needs Down and Enter to choose **Compare pages** first.
  Typing a topic still jumps to it. PoE 1 lists its three local exports
  directly. Both menus were exercised at 34×10, 48×14 and 80×24.
- At 34×10 the draft form showed only the last half of **Details** and
  the action. The base item form now shows the language, format, proposed
  folder, details and save action. Missing data and copies open the
  corresponding chooser and return to the same form. Returning never
  starts a comparison or writes drafts automatically. An existing output
  folder keeps the prompt open for correction.
- A simulated release with one renamed gem, one base item and 1,250
  unrelated records reproduced a wide read before publisher login.
  The original gem publication looked up 1,252 titles in 26 batches.
  The recorded tests now require one direct article lookup, one verification
  and, for gems, a separate check of five site assets. With a complete index
  there were two metadata requests and zero additional article downloads.
  A partial index needs more identity checks. Sign-in precedes the first
  read and the edit token follows successful checks. No live edits were made.
