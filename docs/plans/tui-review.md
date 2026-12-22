# TUI reviewed-areas record

Living record for the terminal interface. Each change updates this file so the
next review can start from the current screen inventory, the evidence already
seen and the open items.

Started 2026-12-15 from `e35ef4fe` on `fix/survey`. The earlier usability record
is [terminal-usability.md](terminal-usability.md).

**Historical evidence note.** Local client caches, snapshots, terminal captures
and synthetic archives used for the counts below are not retained in this
checkout. The evidence is a historical record from this review; the tests and
commands remain current.

## How to repeat the checks

1. Build and install the wheel with the optional TUI dependency, then run
   `pypoe --offline tui` outside the source checkout. Use a disposable working
   folder and `pypoe --config FILE --offline tui` for preference and wiki
   fixtures. This isolates saved settings, caches and review files.
2. Repeat at 144×40, 120×36 and 102×30. Resize while a document, search,
   confirmation or validation error is open. Check visible focus, the current
   selection, the next action and preservation of typed input. Include a
   terminal smaller than 102×30: only Back and Quit may act below that floor,
   and enlarging must not leave a previous confirmation armed.
3. Exercise the actual commands and compare successful outputs, not just
   completion messages. Neither an empty result nor a render-only check
   establishes that an export is complete.
4. Run the offline regression checks:

   ```sh
   pytest tests/unit/tui tests/integration/test_tui_cli.py tests/integration/test_tui_discovery.py
   pytest tests/unit/test_cli_help.py
   ```

   Add the pinned slow editor tests with a complete local data cache. Use
   simulated responses for network, publisher and credential behavior.
   See [Terminal usability](terminal-usability.md#how-to-check-a-change)
   for that procedure. Captures used during this pass were temporary;
   the evidence and its limits are recorded below.

## Entry points

| Command | Launch path | First screen |
| --- | --- | --- |
| `pypoe tui` (`--offline`, `--config FILE`) | `pypoe/cli/commands/terminal.py:launch` → `Shell` | Home (five destinations, one search box) |
| `pypoe tui table --data-dir DIR [--game {1,2}] [--language NAME]` | same launch, `Session` built from the explicit folder, `Shell(initial="table")` | `Browser("table")` over the supplied folder, with Home behind it |

`pypoe tui` discovers a game folder from `PYPOE2_DATA_DIR`, saved settings, the
CLI configuration or cached builds; discovery never contacts the network.
Online startup attempts to restore a remembered Wiki account once, in the background.
`--offline` skips keyring lookup and disables live reads, downloads, cards, sign-in and publication.
The launch code imports only `Session` and `Shell`.

## Reachable screens and actions

| Screen | Reachable with | Main actions | Keys |
| --- | --- | --- | --- |
| Home (`Shell`) | `pypoe tui` | Five destinations, search across destinations and tools, setup warning, context help | Footer: ↑↓ Move, type to filter, Esc Clear/Back, F1 Help, F2 Settings, Ctrl+Q Quit; row: Enter Open |
| Browse menu (`ActionMenu`) | Home → Browse | Gems, Base items, Uniques, Tables, All resources; remembers the last category | ↑↓, type to filter, Enter Open, Esc Back, F1 Help |
| Help menu (`ActionMenu`) | Home → Help | Using PyPoE, CLI reference | same menu keys |
| `Browser` | Browse → category; Home search `Search resources`; `pypoe tui table` | Search names, preview a draft/card or table rows, Actions: Save as…, View wikitext, View gem JSON, Open wiki in browser…, Load online card…, Retry, Technical details | typing, ↓/↑ browse, Enter Details/Actions, `/` Search, Tab search, ←→ Row (tables), Ctrl+←→ First/Last, Esc Back/Clear |
| `Readout` | Browser → Technical details / Source and commands / View wikitext; `Report` is separate | Scroll a long text report | ↑↓ Scroll, Home/End, Esc Back |
| `Reports` / `Report` (gem JSON) | Browser → View gem JSON; Review → Reports | Page through source or reports | ←→ Page, ↑↓ Scroll, Esc Back |
| `SaveNew` | Browser or preview → Save as… | Enter a destination, review the exact file, then create it; shows saved path or error | Enter Review/Create file, ↑↓ Move, ← navigate, Esc Back/Cancel, PgUp/PgDn Details |
| `WikiUpdates` (`Choices`) | Home → Export or Wiki; Home searches like `draft passive` | Save local drafts, Compare pages, Review history, Offline copies, topic lists, Lua module list | type to filter, ↑↓, Enter Open/Configure, Esc Back/Clear, F1 Help |
| `WikiTask` | Wiki → a workflow → topic; Home shortcuts | Choose format/discovery/seed/new pages/folder, read Details, Save drafts or Compare; offline copy and game data shortcuts | Footer: ↑↓ Move, Esc Back, F1 Help, F2 Settings, Ctrl+Q Quit; row: Enter the named action, Enter Toggle for switches; Esc Cancel while reading map series, Esc Stop while busy |
| `LocalPath` (modal) | WikiTask folder or dump; History/WikiCopies browse | Enter or cancel a local path | Enter Use path, Esc Cancel, Ctrl+Q Quit |
| `Confirm` (modal) | Online compare, download, sign-in, browser open, delete saved login, card load | Confirm or cancel an explicitly named action; Cancel is the initial choice | ↑↓ Move, Enter, Esc Cancel, PgUp/PgDn Details |
| `Pages` | Help → Using PyPoE; task details; reports and diffs | Read paged text and open a report | ↑↓ Scroll, ←→ Page, Enter View report, Esc Back |
| `ReviewScreen` | Wiki → Compare pages (after a comparison); Review history | Filter titles, open a diff, mark articles, publication and recheck, view reports | Footer: type to filter, ↑↓ Move, Tab Actions, ←→ Page (over 100 rows), Esc Back, F1 Help, F2 Settings, Ctrl+Q Quit; row: Enter View diff/Details, Space Mark/Unmark |
| `ActionMenu` in review / `PublishBatch` | Review → More options… / Publish N articles… | Switch views, save a review, publish a confirmed batch | menu keys; publication keeps its own confirmation |
| `SavedReview` (`Choices`) | Review → Save review | Return to the review or open the saved selection file | menu keys |
| `WikiCopies` (`Choices`) | Wiki → Offline copies | Choose a saved copy, download English pages, import a wiki audit file, switch back to live | menu keys, Esc Stop while busy |
| `History` (`Choices`) | Wiki → Review history | Reopen a comparison or saved marks; browse another reports folder | menu keys |
| `Manage` (Game data) | Home → Game data; WikiTask → Game data | Choose a cached build, add or identify a folder, verify the build or selected tables, switch game, check latest build or download a specific build | ↑↓ Move, Enter/Enter Select, Tab Source/Actions, F1 Help, Esc Back, Ctrl+Q Quit; prompts use Enter Use folder/Use build/Review download/Verify tables |
| `Manage` (Settings) | Home → Settings; F2; `setting:*` destinations | Language, High contrast, Icons, Game bundles (all open a Select picker); Wiki account, CLI reference (CommandLabel actions below a separator); Save changes only when dirty | ↑↓ Move, Enter Change/Open/Save, F1 Help, Esc Back/Discard changes, Ctrl+Q Quit |
| `ReaderSetup` (modal) | Settings → Wiki account | Verify and remember a bot login, reuse a saved login, sign out, delete a saved login, create a bot password | Tab Next, ↑↓ Move, Enter, Enter Password/Review, Esc Cancel/Back, F1 Help, Ctrl+Q Quit; confirmation before manual sign-in |
| `CLIReference` | Help → CLI reference | Reads help directly from the CLI parser without running commands | typing, Enter, Esc |

## Shared interactions

- Screen and global keys stay in a fixed footer. Actions for the highlighted
  row sit on one fixed line above it. F1 Help groups the visible keys under
  Navigation, Selected item and Global. F2 Settings stays global on main
  screens; other modal screens ignore it, and writes block it.
- Typing on a searchable list focuses its filter. Esc clears the filter
  before returning. Where Space marks a row or toggles a setting, it does not
  switch to the filter.
- Arrows stay within the list. A focused row uses a `▌` rail and a selected,
  unfocused row uses `┆`, so focus does not depend on color. Enter or Space
  reveals a selected row first if manual scrolling has hidden it.
- Screen-level actions use status text on the relevant screen. Confirmations
  begin on **Cancel**. Reading more details does not move that choice.
  Navigation never authorizes a live lookup, download or publication.
- Settings previews preference choices immediately. **Save changes** persists
  every pending preference; Esc restores the original values. Invalid saved
  preferences fall back visibly, stay dirty and keep their repair warning
  until a successful save. **Wiki account** applies immediately and is not
  part of Save; signing out lasts for the session. **CLI reference** is
  read-only. Both are separated from preferences and keep the same aligned
  columns. Home `setting:*` shortcuts locate the same Settings row in every
  mode; offline uses the same rows and shows the account as unavailable.
- End keeps a scrollable document at its bottom through reflow; a new report
  page starts at the top. Selections use the updated filter, and pending
  keystrokes are discarded if an action opens a different screen.

## Workflow evidence

| Area | Workflows and states exercised | Evidence and limits |
| --- | --- | --- |
| Home, Browse and first-run menus | Search destinations; open Game data and Settings without an installed game; open F1 and restore selection; switch between local resources and menu actions | Installed terminal at 34×10 and 80×24, plus focus/layout tests across five other sizes. No inert F3/F4 shortcuts in CLI help. |
| Search and command selection | Correct a typo immediately before Enter; arrow to a result after editing; recover from no matches; find Mjölner without entering the accent; choose exact ItemClasses over Chanceableitemclasses | Real terminal key bursts plus Textual interaction tests. The original source spelling and table identity are retained for export. |
| CLI Reference and guide | Search for commands, open one mode, read full details, return to its selection and filter | All 84 modes exercised at 34×10 in the Textual harness, including End and Esc. Installed-wheel help smoke check; 158 CLI help and guide parser regression cases. No effectful commands were run from the reference. |
| Local draft preview and Save | Open an item draft, inspect a held draft, review the target, save to a new file, and reread the resulting warning. Reject occupied paths and ambiguous multiline pastes without writing or stealing focus | Installed terminal uses actual local export. Textual tests cover literal selector, failing runner, destination collision and queued input, including both terminal and clipboard paste. |
| Table browser | Read rows on both sides of the preview limit, distinguish sampled from complete output, restore a missing table and Retry, fail honestly for a still absent table, save a new full table | Installed terminal previewed all 29 tables available in the partial PoE 2 1.0.0.2.8 cache. At 34×10 the five over-limit exports (BaseItemTypes, ItemVisualIdentity, MicrotransactionPortalVariations, ModFamily and Words) matched the corresponding local CLI exports byte for byte. The largest was 11,018,120 bytes. |
| Documents, small layouts and resizing | End in Help or a long readout; switch report pages; shrink below the usable floor while typing or while a confirmation is armed | Document and report harness checks plus terminal captures. Below 34×10, unsafe actions do not fire; restoring size retains input and resets confirmation to Cancel. |
| Game data and Settings | Select a folder, fail verification and correct one table name, retain saved settings through both launch paths, repair invalid language/theme/icons/game bundles with the displayed fallbacks, retry failed preference save, warn on quit while dirty | Local terminal and offline fixtures. Preferences and saved game folders share one canonical `[Config]` store with legacy `[Terminal]` migration. Explicit table launch never recovers from a bad folder by silently selecting a different source. Preference and copy feedback stays on the owning screen. |
| Wiki account and network choices | Verify/sign out using a fake reader, recheck a changed saved-login identity, and block quit during a credential write. Confirm build, download, comparison and publication effects separately | Tests use fake network and keyring; native keyrings do not provide an atomic compare-and-delete operation. Actual keyring, graphics, CDN and live-wiki operations were not exercised in this pass. |
| Wiki menus and draft/comparison forms | Pick a topic/format and a local destination, review details, retry offline copy import, recover when a selected local copy disappears, and avoid silently switching to the live wiki | Local terminal fixtures and simulated runner; draft and compare retain form options when returning from setup. Live reads are never triggered just by returning from a form. |
| Review and warnings | Keep an article selected after save, reopen its diff instead of saving again, reveal a hidden mark before batch actions, leave and return to search/warnings, and cancel a slow diff after focus moves | Installed terminal with synthetic comparisons, plus selection and delayed-worker tests. Saved-file replacement, deletion and damage are treated as recoverable problems, not as permission to act on a different batch. |
| Publish review | Read the target, build, account and count, page through titles, shrink while armed, and return to Cancel | Terminal with a simulated runner at 34×10 and 77×22. No writes to the wiki; this verifies the confirmation interface, not actual publication. |
| Review History | Sort by parsed time and versioned review number, preserve position through filtering, reopen valid results despite damaged neighbours, and prevent a late read from overriding a newer choice | Installed terminal with local comparison fixtures. A synthetic 4,000-row archive measured roughly 21 ms median for filter rebuilding after the initial render; this is a local CPU measurement, not end-to-end keyboard latency. |

## Remaining limits

- The PoE 2 cache checked here is partial. Availability and preview/export
  correctness of other tables, all draft topics on complete builds and the
  full editor integration are not implied by the cached-table results.
- Real network services, signing in with a real account, retrying an actual
  publication and available terminal graphics protocols need separate tests.
- The screen inventory is not a claim that every combination of data,
  platform, access rights and terminal behavior has been exercised.
  The former standalone applications were retired. Test previews, verification
  and saves through the public shell and the shared CLI contracts.

## Adversarial review: actions and progress (2026-12-15)

These are **open findings**, not implemented changes. Evidence: Textual
`Shell.run_test` compositor output and keyboard input at 96×24, 80×24 and
34×10, Unicode icons, synthetic local review data and simulated draft progress.
No live calls, native font checks or publication. Row numbers below are 1-based.

### Fix interaction failures first

1. **A valid filter can hide every article.** At 34×10, open a history fixture
   from `tests/unit/tui/test_review.py::comparison` with 102 changes, one
   warning and `discovery="quick"`. Mark the first change, press `/`, `0`, ↓.
   The screen reports 102 results but `#results` has room only for its border.
   ↓ changes Mark/Unmark without showing the target. Enter and Space do nothing
   because `Matches.reveal_highlight` correctly rejects an empty viewport.
   `ReviewScreen.compose` and `on_resize` should reserve a visible article
   before allocating batch rows. Collapse batch commands to a single Actions
   trigger at this size. Test visible title, focus rail and working Open/Mark,
   not just the highlighted index.
2. **Paging can change the command under Enter.** At 80×24 with that fixture,
   press Space, Tab, ↓ to focus Warnings, then →. The page changes and Save
   review takes focus. `ReviewScreen.action_page` resets the command index to
   zero even when the command list owns focus. Restrict paging to results and
   preserve command IDs on rebuild. Test that Enter still opens Warnings.
   This does not bypass publication confirmation.
3. **Hints describe the wrong state.** With a review filter open, ↓ or Tab
   changes `Esc Clear` to `Esc Back`, but `action_back` still clears the filter.
   `update_keys` should derive the label from filter visibility, not focus.
   At 34×10 the paged review also drops Ctrl+Q from `KeyBar`; keep essential
   local actions ahead of global hints and expose overflow via F1.

### Reduce eye travel without consuming more result rows

- **Selection:** Home at 96×24 puts Browse on row 4 and Enter Open on row 23.
  Put a compact `Enter Open` key hint at the end of the focused row, or in
  the focused pane title when space is tight. Preserve the focus rail, literal
  item name and stable column widths. Keep global shortcuts in the footer.
  `RowActions` currently shares the footer background and remains a full row
  even when empty. Reuse its shortcut data for F1 rather than duplicating it.
- **Commands:** In Review, article 014 on row 19 is immediately followed by
  Save review on row 20; both lists show a selection rail. Give batch actions
  a labelled, contrasting Actions group and show a command cursor only while
  that group owns focus. Separate Save drafts from fields in `WikiTask`, and
  Save changes/Cancel from preferences in `Manage`. Avoid a new full-height
  screen just to select one of two commands.
- **Progress:** A simulated `Writing drafts` event at 96×24 left Save drafts
  on row 6 and the phase/count on rows 21–22. At 34×10 a wrapped destination
  changing to a page count changed which disabled fields were visible. Replace
  the idle command area with a stable task summary while busy: phase, elapsed,
  count or percentage, and Stop or a write-lock explanation. Keep the outcome
  there. Prefer the existing top status position in Browser and PublishBatch
  over adding a second progress display. Keep unknown totals indeterminate;
  file percentages must not imply overall completion.
- **Visual vocabulary:** `navigation_label` already colors many icons, but
  ordinary command text inherits the row color. `Confirmation.offer` and
  `ReaderSetup` use plain options; `preview`, `retry` and `show` fall back to
  the generic action glyph. `publish` aliases the live icon but not its warning
  color. Use one command presentation for named verbs, icon, keycap and effect
  (open, toggle, local write, live action, destructive action). For confirmations
  show the actual verb instead of `Enter Choose`, keep Cancel first, and reserve
  success/error colors for outcomes. Check both icon families, high contrast
  and monochrome; shape and wording must distinguish commands without color.


### Implementation follow-up

The public shell now requires 102×30. Smaller sizes above describe historical
reproductions, not supported layouts. Check resizing to 101×30 and 102×29:
input should survive, but an armed confirmation must return to Cancel.

At the minimum size, check that the focused row and F1 agree, Tab separates
review commands from articles, and paging never switches the selected command.
During a draft export or comparison, the command gives way to progress. A long
update must not move the fields or hide Stop. Protected downloads must show the
write lock instead. On return, check the outcome and the report shortcut when
a report exists, including after a partial save.


### Wide menus and action proximity

At 102, 120, 144, 190 and 250 columns, the comparison topic shortcut should
stay in one column near the labels. The source belongs above the topics. Check
that only the focused topic shows **Enter Configure**, without trailing arrows.
Commands show their label once, with a plain **Enter** beside it. F1 names the
full action. Filtered results must not repeat that shortcut in the footer.

Keep the review list wide for long titles. Check both a short title and a
wrapped double-width title with **Space Mark** visible. The progress panel and
its write lock should stay within 96 columns even in an ultrawide terminal.
