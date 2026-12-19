# Fast local indexing and previews

Scope: the Textual browser (`pypoe/tui/browser.py`), including All, base items,
gems, uniques and tables. Optimize time to **usable results** and **painted local
draft**, not just throughput. Keep published images, network requests and save,
verification and export commands independent of the preview cache.

## Baseline and targets

**Historical benchmark note.** The local PoE 2 `1.0.0.2.8` client cache and
preview cache used for this probe are not retained in this checkout. The times
and name counts below are historical records and cannot be reproduced here.
Only the bundled unique count of 514 can be checked from repository data.

One sequential probe on this checkout, PoE 2 build `1.0.0.2.8`, English,
Python 3.15.2, fresh XDG preview cache, OS page cache not controlled. Timed
`run_cli(Source.find/export(...))` or `GemReader.read` with a single reader,
using the first two names then revisiting the first. Milliseconds to returned
bytes, **excluding** browser delay, layout and paint; not percentiles.

| Kind | Names (count) | First | Next distinct | Revisit |
| --- | ---: | ---: | ---: | ---: |
| Base item | 1132 (1757) | 1284 | 1557 | 1379 |
| Gem | 1015 (1441) | 3370 | 20 | <1 |
| Unique | 414 (514) | 911 | 353 | 418 |
| Table | 230 (1398) | not measured | — | — |

`Browser.preview` adds 250 ms for non-gem highlights and 65 ms for gems,
even on hits. All waits for the slowest group. Building 5,110 synthetic
`Option` objects with navigation labels took 49–93 ms before `set_options`
or painting. The existing source fingerprint took 7–8 ms on warm storage;
do not weaken it to chase startup time.

Proposed p95 budgets on the same host, including UI scheduling:

- Keystroke to visible matches ≤32 ms; selection to memory-hit paint ≤50 ms.
- Warm worker, new item/gem/unique ≤150 ms; validated disk hit ≤100 ms.
- Reopen to searchable names ≤150 ms; fresh All to first usable group ≤400 ms,
  all groups ≤1.5 s. Fresh single item/gem browser to searchable names ≤1.2 s.
- First uncached item/gem after names ≤1.5 s, measured with no typing pause.
  Report combined open-to-first-draft too, so shifting work earlier cannot hide it.
- Measure table reads by payload size before setting a cold target. Keep the
  existing 64 KiB rejection and no-partial-rows behavior.

## Implementation order (one independently benchmarked change per step)

1. **Make latency reproducible.** Add an opt-in local benchmark with a pinned
   source and isolated cache. Timestamp input, fingerprint, spawn/import,
   context open, table decode, translation hydration, lookup, formatting,
   cache lookup/write, result binding and first refresh after paint request.
   Compare an empty cache/new process, populated cache/new process and live
   session. Include `ItemClasses`, unique aliases, Metadata IDs, mixed queries,
   rapid scrolling and backtracking. Run at least 30 cold starts and 100 warm
   selections; report p50/p95, process starts, cache hits, discarded work,
   peak combined RSS and event-loop stalls. Separate offline and published mode.

2. **Remove repeated startup from base items first.** Extend the isolated
   `tui/gem_reader.py` protocol with typed kind/operation/selector requests.
   Reuse one read-only child per active source and lazy `DataContext` across
   item and gem names and drafts. Share decoded tables, not mutable parser
   arguments, result buffers or request state. Extract the existing CLI read
   logic into shared functions; preserve name ambiguity, ID lookup, language,
   variant output and diagnostics. Do not initialize gem translations for an
   item-only visit. Keep `run_cli` for unsupported sources and child failures;
   never retry a normal validation error as a different query. Gate: no new
   process per warm item and byte parity with CLI fixtures in mixed order.

3. **Make hits immediate and misses latest-selection-first.** Check a bounded
   session LRU before any sleep. Promote validated SQLite hits into it; reuse
   `preview_cache.py` for successful names and drafts when safely fingerprinted.
   Key by protocol/exporter version, source identity, game/build/language, kind,
   operation, exact selector and formatting options. Include bundled database
   or schema identity for source-independent reads. No persistent reuse without
   a trustworthy stamp. Clear on reload/source invalidation. Move SQLite writes
   and pruning off the reply path via a bounded coalescing queue; preserve size
   limits, digest checks and error fallback.

   Replace fixed sleeps with a short coalescing window only for rapid misses.
   Enter must flush a pending delay even for the current entry. Allow one
   in-flight read and one replaceable pending selection; drain stale replies,
   never paint them. Keep generation checks across reloads, timeouts and child
   restarts. Local text paints before optional published cards. Test a rapid
   A→B→C→A sequence, including cache hits while a slow miss is running.

4. **Stream indexes and bound rendering.** Replace the `asyncio.gather`
   display barrier in `load_names` with completed-group updates. Show partial
   counts, failures and remaining kinds. Merge in `RESOURCES` order regardless
   of completion order. Preserve query and explicitly selected `(kind, name)`;
   never open an unrelated partial match on an early Enter. Restore saved
   positions once their group is available. Load item/gem names together from
   shared tables when possible, without blocking bundled names. Reuse unique
   names and aliases together; key table schemas by game and applicable patch.

   Precompute casefolded and punctuation-stripped names, alias targets and
   display labels once. Keep substring, exact-first, alias deduplication and
   compact fallback semantics. Render only visible results plus overscan with
   a logical cursor over the full match list. Preserve scrolling, mouse, Home,
   End, counts and narrow layouts. No arbitrary result truncation or search
   engine dependency. Check against the current matcher on the full corpus.

5. **Cut first-gem work, not just hide it.** Profile `gem_reader._serve` with
   and without its synchronous sample-gem render after names. That render can
   block the first real request; a disk hit for names can instead skip worker
   startup entirely. Compare demand-only versus idle preparation of shared
   tables in interruptible stages. Prioritize a real selection between stages,
   retain pinned-index checks, and skip speculative work when switching away.
   If hydration dominates, load only translation/stat sets needed by the
   selected gem and reuse them. Reject changes that slow item-only sessions or
   merely move the wait to indexing. Avoid pre-rendering the whole catalog.

6. **Finish remaining kinds based on traces.** Reuse the bundled unique parser
   in an isolated reader if startup still dominates. For tables, separate
   schema discovery from data reads; reuse a compatible decoded source only
   when game/build and read semantics match. Keep PoE 1 and unknown-build
   fallbacks. Consider a separate worker only if measured head-of-line blocking
   outweighs additional memory and disk contention.

## Release gates

Extend `tests/unit/tui/test_shell.py`, `test_preview_cache.py`, `test_tables.py`
and reader tests with deterministic request counts, delayed completions,
cache corruption/expiry, changed sources, worker death, offline operation and
save-path isolation. Compare cold, warm and cached previews against CLI output
on a pinned local build. Exercise partial failures, language changes and repeated
open/close cycles; verify no orphan workers or unbounded memory growth. Keep
wall-clock thresholds out of shared CI. Publish before/after numbers per step,
including regressions and missing targets, before removing any fallback.

## Implementation results

Run from the checkout, substituting a local build and its patch, for example:

```sh
python -m tools.browser_benchmark .cache/pypoe2/1.0.0.2.8 1.0.0.2.8 --kind all --warm 4 --runs 3
python -m tools.browser_benchmark .cache/pypoe2/1.0.0.2.8 1.0.0.2.8 --kind gem --warm 4 --runs 30
```

Each trial uses a private XDG cache, first empty and then populated, in two
fresh interpreters. `--profile DIR` records child function profiles for
`pstats` (import, context, decode, translation, lookup and formatting); do not
use profiled timings for acceptance. Measurements use local data. `--published`
also checks the card cache. Highlighting rows never approves an online read.
Timings end at the headless refresh callback. Linux RSS adds the app and
its running reader and CLI children, including shared pages. Other platforms
may report zero.

### Checks by phase

1. The pre-change headless item probe started seven processes for discovery,
   selections, backtracking and an ID. The first, next and repeated item took
   1,185 / 1,516 / 1,230 ms through refresh in that run.
2. The shared reader returned the first item after indexing in 88 ms and the
   next in 327 ms **before UI work**. Eight mixed item and gem requests,
   including name lists and an exact ID, matched CLI stdout byte for byte.
3. In the first item cache probe, a fresh interpreter reopened with six disk
   hits and six subsequent memory hits. The first disk-backed draft painted
   in 24 ms. Busy writes no longer block the reply.
4. A broad All query originally spent 94 ms just binding prebuilt rows.
   Fixed-height logical rows now defer styling to Textual's viewport. In the
   final cold All trials the mixed binding sample had median 9.55 ms, p95
   20.86 ms (27 calls, not just broad queries). Search-to-refresh still costs
   more than binding alone.
5. The sample render cost an immediate Abiding Hex request about 460 ms and
   did not materially help an immediate Ice Nova. The reader now prepares
   only requested data. In separate Ice Nova traces the outer translation
   read fell from 858 to 300 ms with identical output. During development,
   30 cold gem sessions gave 1,448 / 2,164 ms median/p95 first draft and
   139 / 377 ms for 120 distinct-within-session selections. Source edits and
   concurrent tests invalidated some reopen samples; these are not final
   acceptance numbers.
6. A warm unique read took 2 ms before UI work. The canonical table index,
   unique index, alias and canonical drafts, and `ItemClasses.dat` JSON all
   matched CLI bytes. `BaseItemTypes.dat` and `Stats.dat` exceeded 64 KiB and
   correctly returned no rows. The raw table reader shares the compatible
   filesystem, not the wiki builder's dereferenced values.

### Final offline All smoke run

Three cold/reopen pairs, four additional distinct selections per non-table
kind, same build and host as above. Values are **median milliseconds through
refresh**. First drafts are in gem, item, unique, table order in each session;
only gems were selected immediately after open. They are not independent
cold starts by kind.

| Metric | Empty cache | Reopened |
| --- | ---: | ---: |
| First searchable group | 170 | 117 |
| All names | 2,244 | 174 |
| First gem | 2,254 | 41 |
| Open through first gem | 4,116 | 216 |
| First item | 382 | 57 |
| First unique | 189 | 54 |
| First table | 149 | 50 |
| Next distinct gem / item / unique | 120 / 116 / 87 | 77 / 44 / 43 |
| Revisit gem / item / unique | 57 / 56 / 42 | 47 / 36 / 19 |
| Search | 48 | 51 |
| Reader or CLI starts | 1 | 0 |
| Combined peak RSS (MiB) | 617 | 78 |

All three reopened sessions had 21 disk hits each. The small final sample
is not a p95 qualification. Cold indexing, first gem, reopened All and search
missed their budgets even at the median. Warm tail latency remains variable;
keep the fallbacks. Published mode was not benchmarked against live services.
