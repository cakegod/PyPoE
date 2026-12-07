# PyPoE fork plan

**The order is working and fast, then editor UX, then follow-up work.** Start with the existing PoE 2 build: produce verified exports from a local game directory and remove the measured delays that get in a maintainer's way. This work can ship independently of PoE 2 1.0, the downloader, packaging, PoE 1 parity, and a green upstream test suite.

The fork can break compatibility with upstream command names, flags, and configuration. Tests should protect the output we intend to support from the same game data. See the [glossary](../GLOSSARY.md) for the distinction between game builds, schemas, exports, and publishing.

## Milestone 1: Working, fast exports on the existing PoE 2 build

[GGG's full release announcement](https://pathofexile2.com/fullrelease) calls out new and reworked uniques, new skills, and rebalanced support gems. Exercise those export categories using records on the existing build. A flask is a useful smoke test. Verification of 1.0 is a separate run once that build is available.

### Trust the inputs before exporting

- Take an explicit local PoE 2 game directory. Check its game and build identity and fail without contacting the patch service if the directory is wrong or incomplete.
- Pin the game build or verified game-data identity, schema hash, and exporter revision. Validate the tables needed by each requested export using known record IDs, references, and representative values. A successful name lookup or matching row size is insufficient. In the reported pre-1.0 probe on Steam build `26744644`, `BaseItemTypes` decoded all 5,496 rows and found Lesser Life Flask, but loading `Mods` failed with `unpack requires a buffer of 16 bytes`.
- Keep schema import a maintainer operation with explicit, pinned input and a reviewed output. The lookup and export commands never fetch the latest schema. Report the failing table and input identities when a pairing is incompatible.
- Record the game, build, schema, exporter revision, and output format as separate identities. A known pairing can export the data it passed validation for. A structurally readable but unverified pairing can produce an explicitly marked inspection report, but its output is not verified. Reject exports with missing required tables or references. Report missing optional values without replacing them with plausible defaults. Check that the local installation has not changed during a run.

### Keep builds and exports isolated

- Pass the selected game, build, schema, language, and data source explicitly into the export path. Keep the two games' interpretation rules separate and reuse the binary readers. Each execution owns its readers, translations, and diagnostics. Until in-process isolation is proven, use separate processes to extract each build for comparison.
- Make export deterministic without mutating decoded game data. PoE 2 belt rendering currently inserts a charm-slot modifier into the input list, which duplicates the implicit on a repeated export; fix and test this before reusing readers for a batch. Preserve existing domain overrides unless a fixture shows why they should change.

### Produce reviewable output from available data

- Export an ordinary PoE 2 base item, an active skill gem, a support gem, and a named unique that grants a skill. Choose records present on the existing build and confirm their IDs and field values against that build. For the unique, check its own name and modifiers, and the granted skill identity and level; finding its base type does not satisfy this case.
- Verify that the local source actually provides the named unique's definition and grant. The existing wiki-copy utility does not establish that. If the required fields cannot be obtained from a verified local source, report the gap for manual review and leave that case unverified.
- Export a scoped batch from the existing build. Save wikitext and an export manifest with provenance, covered categories, stable IDs, page titles, and failed or unavailable records. When two verified builds are available, compare their exports by stable ID to report added, changed, removed, and disabled records. Otherwise, compare the wikitext with a supplied baseline or review it as a new export. Unknown coverage or a failed record must not look like a removal. Hold the exporter and semantic format fixed across build comparisons where possible; distinguish changes to the game from changes to the exporter or rendering.
- For wiki review, produce separate wikitext diffs against a supplied prior wiki revision or export. Include enough table and reference diagnostics for maintainers to investigate moved layouts and failed records. Re-running with the same inputs must produce equivalent results. Keep this workflow read-only with respect to the game and wiki.
- Verify the selected records and target wiki template directly. Use focused local checks for these paths and regressions; they can run even while the old suite fails collection.

### Measure and remove avoidable work

- Time the verified export of one record and the selected batch on pinned local data. Record wall time, peak memory, and work done, including tables and rows parsed. Separate filesystem and index setup, schema loading, relation and translation work, and rendering. Change the largest avoidable cost first and compare the resulting fields and wikitext with the same input.
- Load only the dependencies, tables, translations, and references needed for the command. Test selective reads against the existing reader where their output should agree. Keep a working export path available while comparing optimizations.

**Exit check:** Run validation and the scoped batch against the existing build, review the output and any diffs, and record the time required to repeat the workflow. Failed validation blocks acceptance of the affected export; document gaps in coverage. A second build is useful for verifying build comparisons but does not gate this milestone. Revalidate the export when 1.0 is available.

## Milestone 2: Standalone editor CLI

The first public editor release verifies **English base items for equipment, flasks, and ordinary currency in both games**, including PoE 2 charms. Cover equipment with implicits and inherent skills explicitly. Gem and named-unique exports are a separate maintainer workflow. Rolled item instances are out of scope. Exclude unreleased placeholders from ordinary lookup and label disabled entries if shown.

### Make lookup fast and scriptable

- `pypoe item` requires no setup or output directory. An explicit game or deliberately configured default selects the matching data and schema. Show candidates and IDs for ambiguous names, and support lookup by exact ID. An explicit game directory remains available; add and verify discovery for supported installs on Windows and Linux.
- Provide lightweight item search from names and IDs without running the full exporter. Keep the game-data ID, display name, and target wiki title distinct; an item may yield more than one wiki variant.
- Produce a small semantic record before rendering readable text, JSON, or wikitext. Share the record envelope and CLI behavior; keep game-specific fields and rules in the game exporters. Version the JSON contract, document units, preserve types, and represent missing, zero, and unavailable values separately. Use deterministic UTF-8 output and a direct file output option. Send results to stdout and progress and diagnostics to stderr, with no ANSI formatting in machine output. Document errors and exit codes and test the CLI offline for each game, including the target template contract.
- Before sharing readers in-process, test two builds and both games in one process, repeated exports, and batch versus individual output. Compare optimized output with the existing reader on the same data. Run real-data and executable checks before release.
- Benchmark startup, local lookup, remote lookup with an empty and populated cache, offline lookup with bundle bytes only and with a derived index, repeated lookups in one process, full batch export, and a two-build comparison. Record the host, build, schema, workload, wall time, CPU time, peak memory, and work done: requests, downloaded and decompressed bytes, tables, and parsed rows. Measure summaries and full wikitext separately. The reported local probe took 14.9 seconds to load the schema and set up the filesystem, versus 0.26 seconds to read and decode the unlinked base-item table; those are component timings, not a lookup baseline.
- Try a small persisted name and ID index before polishing the interface. Report its creation cost separately. Invalidate derived data when its game, build, schema, language, or index format changes. The initial target is **under two seconds from process launch to a cached item summary** on a documented reference machine. Set separate full-wikitext and batch budgets after measurement.

### Prove the no-game path before promising it

- With no suitable local data or cache, tell editors what will be fetched and ask before starting. Scripts can select the patch service explicitly and run without prompts. Resolve and pin a single advertised build for the operation; impose a download byte limit and show progress.
- Keep fetching at the data-source boundary; parsers consume bytes without making requests. Use timeouts and bounded retries for transient transport failures. A decode failure must not trigger a retry.
- Cache only complete, verified files associated with that source and build. Use atomic writes for interruption recovery and guard concurrent access. A missing file must not cause a silent switch to another source or build. A cache can contain everything for an item and nothing for a skill; check whether the requested export has the files it needs instead of treating a cached build as a complete snapshot.
- For online patch-service lookups, check the advertised build before reusing cached data. An explicit local or pinned lookup can skip that check. Offline mode uses only a local installation or usable cache and identifies the build it reads. Return an explicit mismatch if the newest build is unsupported; using an older cached build is a deliberate choice.
- Demonstrate a first download on a clean machine without the game, including budget exhaustion, interruption and recovery, then repeat the same lookup with networking disabled. Start with PoE 2 and verify the same workflow for PoE 1 before the public release.

### Package and release

- Run a small Windows/Linux x86-64 packaging spike in parallel if time permits. Start with a directory bundle and measure its startup. Verify that native bundle decompression, dynamic imports, and bundled schemas work in the packaged process. Keep image and publishing dependencies out of the editor path where practical. Keep the spike private until the distribution questions are resolved.
- Reconcile the root GPLv3 `LICENSE` with the MIT package metadata and older docs before distributing anything. Record what the fork can distribute. Keep raw game assets out of release archives and public fixtures unless redistribution is authorized.
- Ship portable archives that include the executable, runtime, and dependencies. Test `--help`, `--version`, and real lookups on clean Windows and Linux hosts without Python, Git, Poetry, or a separately installed game. Include Unicode and space-containing paths, standard-user access, and a read-only install directory. Document the tested OS versions and Linux runtime baseline. Publish checksums, license notices, and a versioned Python package under a verified distribution name for developers, with source setup in the contributor docs.

**Exit check:** Representative base equipment, flasks, and currency pass the same output checks in both games. An editor on either platform can unpack one download, fetch game data within the byte limit, and repeat the lookup offline. The developer package and standalone builds pass the same offline CLI contract checks.

## Follow-up work

Restore full test collection and add offline CI when it helps contributors catch regressions. Replace the tests that depend on the removed private map or obsolete entry points and separate live-data checks from the default suite. This work can land earlier if convenient; it does not gate either milestone.

Expand raw table inspection and batch export beyond the scoped wiki workflow using the same game selection, data source, and output conventions. Keep raw table diffs, semantic build comparisons, and wiki text diffs distinct. Expand coverage for modifiers, passives, and other wiki data based on the maintainers' needs. Add a report for stale override IDs when it becomes useful. Keep working exporters available until their replacements cover the workflows still in use.

Give wiki maintainers a separate publishing workflow. A `wiki plan` records the target wiki, page, base revision, proposed text, source build, exporter revision, and content hash. `wiki apply` submits that reviewed content without regenerating it and rejects changed page revisions. Report success, conflicts, and failures per page; keep retries resumable and rate-limited. Accept credentials without putting them in command arguments. Keep local export independent of publishing dependencies and credentials.

## What the repository review established

- The reviewed upstream `dev` revision and the checkout base matched at `f29af41`. Pytest reported 1,898 collected tests and one collection error in the legacy item test. The PR workflow runs pre-commit without an explicit pytest step. The review correctly identifies eager loading, Windows-only autodiscovery, HTTP retries around decoding without an explicit timeout, shared stdout, the default latest-schema import, and the GPLv3/MIT discrepancy.
- Upstream opened a second filesystem and relational reader for keyword links. The working-tree fix already avoids that on normal PoE 2 exporter paths. It does not isolate the process-global translation registry. An offline probe showed that installing a second build's quantifier changed the result returned through an existing handler.
- An offline probe reproduced the belt mutation: exporting the same record twice added a second copy of the charm-slot implicit. The previous performance profile measured one flask workload, so its improvement does not establish launch coverage or the best optimization for the remaining work. The reported Steam-build probe was not independently reproduced here, and actual 1.0 data and standalone artifacts still need release validation.

## When to consider Rust

| Approach | Decision |
|---|---|
| Reuse the Python readers and reduce unnecessary reads and downloads | Start here. It reuses the known export behavior and tests whether reducing work solves the latency. |
| Port the `.dat` reader or another measured CPU hotspot | Prototype if it still dominates on the same local input after reducing work. The reported base-table decode does not justify a DAT port. Compare output, wall time, and memory before keeping a port. |
| Build a standalone Rust CLI | Evaluate separately if bundling the Python implementation cannot meet the clean-install goal on a supported platform. A native CLI by itself would still need to fetch and interpret game data. |

Rust is not a requirement for the first release. The decision should follow evidence from the benchmark or a concrete packaging blocker.
