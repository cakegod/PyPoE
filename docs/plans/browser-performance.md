# Fast local indexing and previews

Scope: the Textual browser (`pypoe/tui/browser.py`), including All, base items,
gems, uniques and tables. Optimize time to **usable results** and **painted
local draft**, not just throughput. Keep published images, network requests
and save, verification and export commands independent of the preview cache.

**Historical benchmark note.** The local client caches and preview caches used
for the earlier probe are not retained in this checkout. Measured times, name
counts and client totals from that probe were removed. Current bundled unique
counts are documented in [the PoE 2 unique guide](../guides/poe2-uniques-1.0.md).

## Baseline and targets

Earlier probes measured first results, distinct revisits and hits for base
items, gems, uniques and tables on a pinned local build. They also found that
highlighting and building option rows added visible work on hits, and that
source fingerprinting was cheap enough to keep. Use the same profiler and
workloads when comparing later changes on a machine with a pinned cache.

Set budgets relative to the baseline for the same host:

- Keystroke to visible matches, selection to memory-hit paint, warm worker,
  validated disk hit and reopened searchable names each get an explicit budget
  after measuring the baseline. Report combined open-to-first-draft so moving
  work earlier cannot hide latency.
- Fresh single-resource and All views have separate targets; a cold item or gem
  is measured with no typing pause.
- Measure table reads by payload size before setting a cold target. Keep the
  existing 64 KiB rejection and no-partial-rows behavior.

## Implementation order (one independently benchmarked change per step)

1. **Make latency reproducible.** Add an opt-in local benchmark with a pinned
   source and isolated cache. Timestamp input, fingerprint, spawn/import,
   context open, table decode, translation hydration, lookup, formatting,
   cache lookup/write, result binding and first refresh after paint request.
   Compare an empty cache/new process, populated cache/new process and live
   session. Include `ItemClasses`, unique aliases, Metadata IDs, mixed queries,
   rapid scrolling and backtracking. Report percentiles, process starts, cache
   hits, discarded work, peak combined RSS and event-loop stalls. Separate
   offline and published mode.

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

## Implementation results

The implementation added isolated preview reading, bounded session and disk
caches, coalesced latest-selection reads, completed-group updates and bounded
rendering. Reopened previews and search no longer repeat the full startup
work in the common case. Keep the benchmark available for future measurements
on pinned caches; do not treat historical timings as current results.

## Release gates

Extend `tests/unit/tui/test_shell.py`, `test_preview_cache.py`, `test_tables.py`
and the focused integration tests with each change. Keep byte parity between
preview output and fresh CLI exports, and verify corruption fallback, cache
expiry, source invalidation and canceled selections.
