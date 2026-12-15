# TUI reviewed-areas record

Living record for the terminal interface. Each change updates this file so the
next review can start from the current screen inventory, the evidence already
seen and the open items.

Started 2026-12-15 from `e35ef4fe` on `fix/survey`. The earlier usability record
is [terminal-usability.md](terminal-usability.md).

## How the interface is checked

- **Real terminal.** Run `pypoe --offline tui` and
  `pypoe tui table --data-dir DIR` in a pseudo-terminal, send real keys, and
  capture the screen as plain text and with colour codes at 96×26, 48×14 and
  34×10. Resize a running session and capture again. Captures are temporary
  evidence during a review; this file keeps the conclusions.
- **Automated gates.** `pytest tests/unit/tui tests/integration/test_tui_cli.py
  tests/integration/test_tui_discovery.py`, `ruff check`, `ruff format --check`
  and `ty check`. A change that can affect an export also runs the PoE 2 export
  gate when a `1.0.0.2.6` build cache is present.
- **What cannot be checked here.** This workspace has no PoE 2 build cache and
  no wiki access. Local unique previews, table schema browsing, help, settings,
  game-data validation, wiki forms and empty states are exercised for real.
  Saved PoE 2 exports, live comparisons and publication are covered by the
  simulated-runner tests only. No screen is described as looking right unless
  its capture was read.

## Entry points

| Command | Launch path | First screen |
| --- | --- | --- |
| `pypoe tui` (`--offline`, `--config FILE`) | `PyPoE/cli/commands/terminal.py:launch` → `Shell` | Home (five destinations, one search box) |
| `pypoe tui table --data-dir DIR [--game {1,2}] [--language NAME]` | same launch, `Session` built from the explicit folder, `Shell(initial="table")` | `Browser("table")` over the supplied folder, with Home behind it |

`pypoe tui` discovers a game folder from `PYPOE2_DATA_DIR`, saved settings, the
CLI configuration or cached builds; discovery never contacts the network.
`--offline` disables live reads, downloads, cards, sign-in and publication.
The launch code imports only `Session` and `Shell`.

## Reachable screens and actions

| Screen | Reachable with | Main actions | Keys |
| --- | --- | --- | --- |
| Home (`Shell`) | `pypoe tui` | Five destinations, search across destinations and tools, setup warning, context help | ↑↓ Move, Enter Open, type to filter, Esc Clear/Back, F1 Help, Ctrl+Q Quit |
| Browse menu (`ActionMenu`) | Home → Browse | Gems, Base items, Uniques, Tables, All resources; remembers the last category | ↑↓, type to filter, Enter Choose, Esc Back, F1 Help |
| Help menu (`ActionMenu`) | Home → Help | Using PyPoE, CLI reference | same menu keys |
| `Browser` | Browse → category; Home search `Search resources`; `pypoe tui table` | Search names, preview a draft/card or table rows, Actions: Save as…, View wikitext, View gem JSON, Open wiki in browser…, Load online card…, Retry, Technical details | typing, ↓/↑ browse, Enter Details/Actions, `/` Search, Tab search, ←→ Row (tables), Ctrl+←→ First/Last, Esc Back/Clear |
| `Readout` | Browser → Technical details / Source and commands / View wikitext; `Report` is separate | Scroll a long text report | ↑↓ Scroll, Home/End, Esc Back |
| `Reports` / `Report` (gem JSON) | Browser → View gem JSON; Review → Reports | Page through source or reports | ←→ Page, ↑↓ Scroll, Esc Back (Report also F6 Close) |
| `SaveNew` | Browser or preview → Save as… | Enter a destination, review the exact file, then create it; shows saved path or error | Enter Review/Create file, ↑↓ Move, ← navigate, Esc Back/Cancel, PgUp/PgDn Details |
| `WikiUpdates` (`Choices`) | Home → Wiki; Home searches like `draft passive` | Save local drafts, Compare pages, Review history, Offline copies, topic lists, Lua module list, Wiki preferences | type to filter, ↑↓, Enter Choose, Esc Back/Clear, F1 Help |
| `WikiTask` | Wiki → a workflow → topic; Home shortcuts | Choose format/discovery/seed/new pages/folder, read Details, Save drafts or Compare; offline copy and game data shortcuts; Apply preferences | ↑↓ Move, Enter the named action, Space Toggle new pages, F1 Help, Esc Back; Esc Stop while busy |
| `LocalPath` (modal) | WikiTask folder or dump; History/WikiCopies browse | Enter or cancel a local path | Enter Use path, Esc Cancel |
| `Confirm` (modal) | Online compare, download, sign-in, browser open, delete saved login, card load | Confirm or cancel an explicitly named action; Cancel is the initial choice | ↑↓ Move, Enter Choose, Esc Cancel, PgUp/PgDn Details |
| `Pages` | Help → Using PyPoE; task details; reports and diffs | Read paged text and open a report | ↑↓ Scroll, ←→ Page, Enter Open report, Esc Back |
| `ReviewScreen` | Wiki → Compare pages (after a comparison); Review history | Filter titles, open a diff, mark articles, publication and recheck, view reports | type to filter, `/` Find title, ↑↓ Move, Enter Open, Space Mark, Tab Actions, ←→ Page (over 100 rows), Esc Back, F1 Help |
| `ActionMenu` in review / `PublishBatch` | Review → More options… / Publish N articles… | Switch views, save a review, publish a confirmed batch | menu keys; publication keeps its own confirmation |
| `SavedReview` (`Choices`) | Review → Save review | Return to the review or open the saved selection file | menu keys |
| `WikiCopies` (`Choices`) | Wiki → Offline copies | Choose a saved copy, download English pages, import a wiki audit file, switch back to live | menu keys, Esc Stop while busy |
| `History` (`Choices`) | Wiki → Review history | Reopen a comparison or saved marks; browse another reports folder | menu keys |
| `Manage` (Game data) | Home → Game data; WikiTask → Game data | Choose a cached build, add or identify a folder, verify the build or selected tables, switch game, check latest build or download a specific build | ↑↓ Select, Enter Choose, Tab Source/Actions, F1 Help (advertised), Esc Back; prompts use Enter Apply |
| `Manage` (Settings) | Home → Settings; `setting:*` destinations | Language, Appearance, Wiki account, Icons, Load cards, Wiki preferences, Save changes, Cancel/Back | ↑↓ Move, Enter Choose, Space Toggle on Load cards, Esc Back/Cancel |
| `ReaderSetup` (modal) | Settings → Wiki account | Verify and remember a bot login, reuse a saved login, sign out, delete a saved login, create a bot password | Tab Next, ↑↓ Move, Enter Choose/Password/Review, Esc Cancel/Back; confirmation before sign-in |
| `TaskBrowser` (modal, reference) | Help → CLI reference | Search 38 commands, read purpose and modes; reference only, never runs | typing, Enter Modes/Tasks, `/` Filter, Esc Clear/Close |
| `UniqueApp`/`TableApp`/`PreviewApp`, `LocalDiscovery`, `BuildVerify`, `ReadForm` | No public entry point (tests only) | Not reachable from `pypoe tui` or `pypoe tui table` | see the modules |

## Shared interactions

- Typing on any list focuses its search field and filters immediately.
  `Esc` clears a filter first, then goes back one level.
- Long lists keep the highlighted row in view on resize. The focused row has
  a `▌` rail and accent colour; an unfocused selected row has `┆`.
- Every operation that reads from the network, writes files or publishes has
  its own confirmation with **Cancel** first. No navigation or highlighting
  starts one.
- The status line uses the same semantic icons and colours across screens
  (`error`, `warning`, `working`, `success`, `info`). Key bars wrap whole
  key/action pairs and keep the primary action and `Esc` first on narrow
  terminals.
- Settings changes preview immediately and only persist with **Save changes**;
  `Esc` restores the original language, theme, icons and card preference.

## Reviewed areas

| Area | Evidence seen | Changes | Status |
| --- | --- | --- | --- |
| Baseline pull and suites | Fast-forward `c2491693..e35ef4fe` (290 commits); 230 TUI tests pass in 338 s; `ruff`/`ty` clean | none yet | reviewed |
| Home and navigation | Real PTY at 96×26, 48×14, 34×10; live resize; search `uniques`, `data`, `game`, `settings`, `help`; F1 | pending | in progress |
| Browse menu and `Browser` (uniques, table schemas) | Real PTY 96×26, 48×14; preview Widow's Reign; Actions; table preview failure and schema list | pending | in progress |
| Game data and Settings | Real PTY 96×26, 48×14, 34×10; Tab focus Source; F1 does nothing in the modal although Game data advertises it | pending | in progress |
| Wiki menus and `WikiTask` | Real PTY 96×26, 34×10; offline workflows and topic list; Saves form shows New folder, Details and Game data shortcut | pending | in progress |
| Help and CLI reference | Real PTY 96×26; Help → Using PyPoE; CLI reference 38 commands and modes | CLI help still mentions F3/F4 (inert) | open |
| Test-only screens | Not reachable from a public entry point | none yet | open |
| Wiki comparison, review, history, copies, publication, sign-in | Read in code and tests only; no data, copy or network here | none yet | open |
| Docs and guides | `pypoe tui --help` text lists F3/F4; `docs/guides/export.md` says Tab switches Home sections | pending | in progress |

## Open items

- Remove the stale F3/F4 and “Tab switches sections” claims from help and the
  guide.
- Make F1 context help work in the modal screens that define `help_text`
  (`Manage` and `ReaderSetup`), or stop advertising it.
- Review the remaining reachable screens in a real terminal where data allows,
  and record the limitation for live/wiki screens.
- Decide whether the test-only `PreviewApp`/`UniqueApp`/`TableApp`,
  `LocalDiscovery`, `BuildVerify` and `ReadForm` components should be deleted
  or exposed again.

## Decisions needed from a person

- None yet. The test-only components are a product decision: delete the old
  task-host screens, or provide a public entry point for them.
