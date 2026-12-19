# Terminal usability review

**Historical review note.** Measurements and fixture totals from local client
caches, offline snapshots and terminal captures in this review are not
retained in this checkout. Those unverified numbers were removed. The user
flows and test commands below remain current.

The baseline is `84a95a72` on `fix/survey`. The user-facing entry points are
`pypoe tui` and `pypoe tui table`. An editor should be able to find a resource,
inspect what will be saved and return to the same place. Network reads, local
writes and publication each require an explicit choice.

## How to check a change

- Run `pytest tests/unit/tui tests/integration/test_tui_cli.py tests/integration/test_wiki_editor.py`.
  Use offline fixtures and simulated network responses for publication, sign-in
  and downloads. No credentials or live edits are needed.
- Run the program in a terminal as well. Check focus, the current selection
  and the next available action at wide and short sizes. Resize while a
  submenu, long item, confirmation or error is open. Check compact widths and
  resize across the compact breakpoint.
- Check Wraeclast and Contrast, the Nerd Font and Unicode settings and
  `NO_COLOR=1`. A focused row and a selected row must remain distinguishable.
- For local latency, use the [browser benchmark](browser-performance.md#implementation-results)
  with the same build and workload on both revisions.

## Initial walk-through

In a real pseudo-terminal, `pypoe --offline tui` opened Browse, searched
Uniques for Widowhail, opened details, resized to a compact layout, opened
Actions and exited cleanly. Textual captures also covered Home with and
without local files, Game data, Settings, Help, CLI reference, Wiki, copies,
history, advanced exports and a PoE 2 gem draft on a pinned build.

The walk-through exposed clipped source labels, repeated headings, unrelated
menu icons, unhelpful empty file prompts and crowded forms at short heights.
The original color assertion also failed in a monochrome terminal.

## Layout and navigation

- Shared height rules apply when opening a dialog or resizing one. Short
  terminals keep command choices, build labels and language labels readable;
  very narrow widths drop the build label whole.
- Browse, Help, Language and action menus have one title with the corresponding
  icon. The selected resource, source and key hints keep separate roles.
- A queued `draft passive` followed immediately by Enter used to lose its
  space and find nothing. The same key events now open the local passive draft
  form. A common list handler also routes paste and preserves Space for
  marking reviews. With no matches, Enter and Down leave the filter editable.
  Esc restores the starting row. The language picker opens on the active
  language, and a successful copy import selects the new file.
- Home and Wiki share topic shortcuts. Entering `draft passive` on Home opens
  the same form as Home → Export → Passive skills in one submission. Setting
  searches, including `language`, locate the matching Settings row; Enter
  opens its picker or action. Browse remains a quick picker. Leaving a browser
  returns to Home, and reopening Browse highlights the last resource category.
  A resource search keeps its query in the browser so Home is ready for the
  next task.

## Search and preview

- Keep one option per source entry and render only visible labels. Entries
  with identical text keep independent mouse targets. A narrower query that
  still selects the same record updates the count without starting a second
  read. A delayed response test covers both the count and pane height.
- Typing while previews load must not change row heights or show a count for
  an older query. Broad queries, no-match states and clearing the input are
  covered with the full local name corpus.
- A local benchmark showed that reopened search and preview work was dominated
  by layout and broad queries. The preview cache holds display data only;
  saving still runs a fresh local export.
- In compact layouts the detail view gained room by removing repeated headings
  and hiding the inactive search box. Tab or Esc brings back the query. A
  mixed search names unavailable categories and offers retry. Enter during
  indexing shows a pending request, with Esc to cancel it and keep typing. Tests
  delay a group, retry a failed index and click individual duplicate names.

## Wiki export and review

- Run the pinned integration pair explicitly because the standard test
  selection skips these checks. Use
  `PYPOE_DATA_DIR=/path/to/1.0.0.2.8 pytest -m slow tests/integration/test_wiki_editor.py`.
  The tests operate the visible folder, report and search controls. They
  compare saved Lua and JSON with release output byte for byte, page through a
  large module and check that a partial comparison cannot be selected for
  publication.
- Offline snapshot results depend on the scope of the game cache and wiki
  snapshot. Treat fixture totals as fixture results, not live wiki statistics.
- Compact Wiki screens previously showed only a subset of rows while both
  visible rows started comparisons. The reorganized Wiki screen fits its
  actions and PoE 2 draft topics, including modules and tables. Draft forms can
  be reached with fewer steps, and an unfiltered comparison requires choosing
  **Compare pages** first. Typing a topic still jumps to it. PoE 1 lists its
  local exports directly. Both menus are exercised at wide and compact sizes.
- Compact draft forms show the language, format, proposed folder, details and
  save action. Missing data and copies open the corresponding chooser and
  return to the same form. Returning never starts a comparison or writes
  drafts automatically. An existing output folder keeps the prompt open for
  correction.
- A simulated release with renamed and unrelated records reproduced a wide
  read before publisher login. The updated flow requires a direct article
  lookup, one verification and a separate check of gem site assets. With a
  complete index it avoids extra article downloads; a partial index needs more
  identity checks. Sign-in precedes the first read and the edit token follows
  successful checks. No live edits were made.
