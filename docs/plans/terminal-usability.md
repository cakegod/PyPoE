# Terminal usability review

The baseline is `84a95a72` on `fix/survey`. The user-facing entry points are
`pypoe tui` and `pypoe tui table`. An editor should be able to find a resource,
inspect what will be saved and return to the same place. Network reads, local
writes and publication each require an explicit choice.

## How to check a change

- Run `pytest tests/unit/tui tests/integration/test_tui_cli.py tests/integration/test_wiki_editor.py`.
  Use offline fixtures and simulated network responses for publication, sign-in
  and downloads. No credentials or live edits are needed.
- Run the program in a terminal as well. Check focus, the current selection
  and the next available action at 96×26 and 48×14. Resize while a submenu,
  long item, confirmation or error is open. Use 34×10 as a stress check.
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
  opens the same form as Wiki → Save local drafts → Passive skills in one
  submission. `language` opens the picker. `cards` only locates the setting.
  Twelve searches were exercised at 34×10 and 80×24. Browse remains a
  quick picker. Leaving a browser returns to Home, and reopening Browse
  highlights the last resource category. A resource search keeps its
  query in the browser so Home is ready for the next task.
