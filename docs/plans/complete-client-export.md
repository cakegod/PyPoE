# Master plan: complete client export for PoE 1 and PoE 2

**Status:** proposed implementation plan, not a feature announcement. Reviewed 2026-12-14.

> Every accessible client-side file is accounted for, preserved in its original
> format, optionally decoded into supported formats, and recorded in a verifiable
> manifest. Nothing is silently skipped.

**Long-term goal.** The [wiki update plan](wiki-updates.md) takes priority now.
Editors do not need a full client export to update the wikis.

**First milestone for complete export:** inventory a real build offline, export its available
original bytes and verify them independently. Start with one shared engine and a small CLI
and TUI workflow. More decoders, a richer file browser and complete downloads
must not be prerequisites for preserving a file.

## Roadmap

Each phase has a checklist and an exit test. The [delivery backlog](#delivery-backlog)
retains the original 16 recommendations. Phases 1–4 deliver the first offline
workflow. Add phase 5 for acquisition. Phases 6–9 extend a verified snapshot;
they are not prerequisites for preserving original bytes. Apply phase 10 limits
from the first prototype and run its qualification tests before each release.

| Phase | Deliverable | Depends on | Priority |
| --- | --- | --- | --- |
| [1](#phase-1) | Inventory, lossless identities and source consistency | — | Critical |
| [2](#phase-2) | Streaming preservation, safe destinations and recovery | 1 | Critical |
| [3](#phase-3) | Formal manifests and independent verification | 1–2 | Critical |
| [4](#phase-4) | Offline CLI, TUI and verification dashboard | 1–3 | Critical |
| [5](#phase-5) | Consent-based acquisition | 1, 4 | Critical for missing assets |
| [6](#phase-6) | Optional decoding and resource exporters | 2–4 | High |
| [7](#phase-7) | Incremental snapshots, deduplication and restoration | 1–4 | High |
| [8](#phase-8) | Build comparison and patch analysis | 3; 6 for structured diffs | High |
| [9](#phase-9) | Schema explorer, relationships and global search | 4, 6 | High |
| [10](#phase-10) | Performance, portability and failure testing | Every shipped phase | Release gate |

## What counts as complete?

A run covers one game, one pinned source snapshot and one explicit scope. A
both-games operation queues two runs with separate inventories, outputs and
verdicts. A patch label alone is not a snapshot. Record the index digest, source
roots and identities, the evidence for the build (including `unknown`), and the
rules used to discover files. Never mix patches to fill gaps.

| Scope shown to the user | Required evidence |
| --- | --- |
| **Local snapshot** | All regular files in the approved client roots, all reachable GGPK file entries and all logical records backed by local bundles. Retain the index and original containers as files too. List indexed records whose bundles are absent separately. |
| **All indexed assets** | Every bundle and every file record in each selected index, including unnamed records, unused bundles and every locale. A missing bundle blocks this claim even if the existing build verifier passes. Does not imply a full installation. |
| **Everything** | Union of the two scopes above, without filters. Requires a valid index for indexed coverage. If no index exists, offer local snapshot only and report indexed coverage as unknown. |
| **Selection** | Explicit filters or chosen entries. Record filters and excluded counts against the inventory. Never label this result “Everything”. |

- **Original** means exact bytes before conversion. For a bundle member, use its
  decompressed byte span; for a GGPK member, its stored payload. Preserve a DDS
  alias as the alias, not the texture it references. Preserve physical containers
  independently of their members so a full export can restore the source files.
- Include unknown extensions, localized variants, empty files, duplicate content
  and paths hidden by another storage layer. Content sharing is allowed only if
  every occurrence remains independently addressable and restorable.
- Show roots before scanning. Do not follow links outside the roots or collect
  unrelated user folders. Account for links, special files, inaccessible paths,
  excluded subtrees and enumeration errors explicitly. An unreadable subtree is
  **unknown coverage**, not an empty directory. Reject output inside an input root.
- No claim about server-only information, files absent from every supplied source
  and index, or the semantic accuracy of unknown fields. External snapshots,
  published wiki pages and artwork from other services are not client originals.

## Review: what exists today

Checked means a building block exists, not that it satisfies the end-to-end guarantee.

- [x] [Source discovery](../../pypoe/game/source/discovery.py) and [TUI source management](../../pypoe/tui/manage.py): switch games, folders and builds, choose a language, verify or confirm a download.
- [x] [Storage readers](../../pypoe/game/storage/): loose files, GGPK records, bundle indexes, packed names, file spans, chunk decompression and DDS resolution.
- [x] [Downloader](../../pypoe/game/source/fetch.py): fetch selected or default table dependencies and supporting assets, validate bundles and reuse verified downloads after interruption.
- [x] [Cache manifest](../../pypoe/game/source/manifest.py): build metadata, SHA-256 and size for downloaded files, index pinning helpers and partial-cache tracking. This is **not** an export manifest.
- [x] [Table export](../../pypoe/table_export/): schema-based selection, named paths, multiple tables, JSON and optional Parquet. `--all` walks the specification, not every physical variant.
- [x] [Format readers](../../pypoe/game/formats/): DAT, item/object templates, translations, passive graphs and other specialized readers. Some are used only internally.
- [x] [TUI browser](../../pypoe/tui/browser.py): table previews for both games, PoE 2 item/gem drafts and snapshot uniques. [CLI reference](../../pypoe/tui/reference.py) describes additional CLI-only exports.
- [x] [Atomic file output](../../pypoe/support/atomic.py) with optional no-overwrite publication, plus [bundle property tests](../../tests/unit/game/storage/test_bundle_properties.py) and [cached table tests](../../tests/integration/test_cached_tables.py).

### Why stitching these together is insufficient

1. [Index lookup](../../pypoe/game/storage/bundle.py) returns the **last** matching file hash. Directory records are keyed by hash. [FileSystem](../../pypoe/game/storage/filesystem.py) prefers one source per path and its merged tree can hide other entries. These are lookup tools, not lossless enumerators.
2. Default build verification checks the bundles selected by `fetch`, not the complete index. PoE 2 default table selection also filters by known schema. A present bundle is not necessarily a readable or correct bundle.
3. [Table planning](../../pypoe/table_export/plan.py) keys outputs by schema name and can skip absent tables. Language fallback can resolve a different file than the one requested. Neither behavior is suitable for raw inventory.
4. [TUI previews](../../pypoe/tui/runner.py) capture bounded output. Table saving requires a complete nonempty preview within the 64 KiB limits. A multi-million-file job needs a separate execution and reporting path, not a larger preview buffer.

### Offline baseline, not a completeness certificate

**Historical sample note.** These measurements came from two local cache
indexes during review. Neither index is retained in this checkout, so the
counts and byte totals below cannot be reproduced here.

Measured against those two local cache indexes. Count index **rows**,
then test whether each row's referenced bundle path exists on disk. Sum the
uncompressed row lengths for logical bytes. No download, payload validation or
full decode was performed. Neither sample had duplicate file hashes; test those
with synthetic inputs anyway.

| Build | Index rows | Bundle files present / indexed | Rows with a local bundle | Logical bytes, all rows |
| --- | ---: | ---: | ---: | ---: |
| PoE 1 `3.30.0.9.2` | 3,013,659 | 32 / 48,473 | 168,307 | 169,699,898,734 |
| PoE 2 `1.0.0.2.8` | 4,929,426 | 211 / 28,083 | 806,981 | 169,271,572,257 |

The logical totals are **not download sizes**. Original containers, filesystem
allocation, manifests, staging and optional conversions need additional space.
These caches are useful negative tests: neither should pass “Everything” offline.

### Table coverage in the same samples

Compare case-insensitive logical names from PoE 1's top-level `Data` directory
and PoE 2's default `Data/Balance` and `Data` lookup with the selected built-in
layouts. These counts do not include every localized or duplicate physical path.

| Game | Built-in layouts | Default tables discovered | Matching names | Unmatched | Name coverage |
| --- | ---: | ---: | ---: | ---: | ---: |
| PoE 1 | 999 | 983 | 968 | 15 | 98.47% |
| PoE 2 | 1,398 | 1,107 | 1,096 | 11 | 99.01% |

For example, `AbyssMonsterModReplacement` (PoE 1), `AtlasPoem` and `EventCoins`
(PoE 2) lacked matching layouts in these samples. Keep them as raw-export test
cases. A matching name is not proof that the columns decode correctly.

### Representation constraints confirmed on both indexes

The [bundle reader](../../pypoe/game/storage/bundle.py) unpacks the path hash
as an unsigned 64-bit integer (`<Q`). Counting the raw hash column in the same
samples gave the following results. These are counts of rows, not collisions.

| Game | Above SQLite signed `INTEGER` maximum (`2^63−1`) | Above JavaScript safe integer maximum (`2^53−1`) |
| --- | ---: | ---: |
| PoE 1 | 1,507,582 | 3,012,285 |
| PoE 2 | 2,466,791 | 4,927,060 |

All 243 local bundle headers declared the same decompressed size as their index
entries. That checks a header field, not the contents or origin of the payload.

## Delivery backlog

These IDs track the original recommendations, not a second set of tasks. Effort
is relative, not a time estimate. Items 1–3 can ship early using the existing
CLI; they must not present schema-based `--all` as a complete client export.
Start the preservation work with inventory (5), then the worker and raw extraction
(4, 6). Include phase 3 verification before offering any completeness verdict.

| ID | Deliverable | Phase | Priority | Effort |
| ---: | --- | --- | --- | --- |
| 1 | Separate previews from export eligibility | 4 | Critical | Small |
| 2 | Multi-table selection and export all | 4 | Critical | Small–medium |
| 3 | JSON options and Parquet in the TUI | 4 | Critical | Small |
| 4 | Background export manager | 2–4 | Critical | Medium–large |
| 5 | Physical file and table discovery | 1 | Critical | Medium |
| 6 | Raw filesystem browser and extraction | 1–4 | Critical | Large |
| 7 | Complete bundle download profiles | 5 | Critical | Large |
| 8 | Unknown table preservation and diagnostics | 1–3, 6 | High | Medium |
| 9 | SQLite, CSV and JSON Lines | 6 | High | Medium |
| 10 | All languages and localized variants | 1, 6 | High | Medium |
| 11 | Execute existing specialized CLI exporters in the TUI | 4, 6 | High | Medium–large |
| 12 | Metadata, translation and graph exports | 6 | High | Medium–large |
| 13 | PoE 1 and PoE 2 resource parity | 4, 6 | High | Large |
| 14 | Generic artwork and asset conversion | 6 | Medium | Large |
| 15 | Export Everything wizard | 4–5 | High | Medium |
| 16 | Advanced proprietary format decoders | 6 | Ongoing | Very large |

## Missing features: implementation checklist

Use one shared export service outside Textual. Keep storage iteration in
`game/storage`, acquisition in `game/source`, and reuse `table_export` for decoded
outputs. CLI and TUI must submit the same validated plan and read the same job
state. Each phase below has a testable exit condition.

### Shared architecture

Proposed module boundaries, not existing import paths:

| Location | Responsibility |
| --- | --- |
| `pypoe/game/storage/`, `game/source/` | Lossless iterators, archive readers, cache verification and acquisition. |
| `pypoe/export/{inventory,registry,selection,plan}.py` | Inventory, game-aware capabilities, validated filters and immutable requests. |
| `pypoe/export/{jobs,progress,manifest,raw}.py` | Worker queue, event stream, recovery, original bytes and independent verification. |
| `pypoe/export/{metadata,translations,graphs}.py`, `export/formats/` | Optional decoders and writers, including `csv.py`, `jsonl.py` and `sqlite.py`. Adapt `pypoe/table_export/` rather than duplicating JSON and Parquet. |
| `pypoe/tui/{filesystem,resource_browser,export_options,export_wizard,export_manager}.py` | Lazy views, validated forms and job controls. No independent extraction logic. |
| `pypoe/cli/commands/` | Scriptable access to the same requests, status events and exit codes. |

Keep the CLI usable without Textual. Optional writers and converters should
advertise dependencies during analysis, not fail halfway through a raw export.

<a id="phase-1"></a>

### 1. Freeze the inventory and define identity — required first

- [ ] Define a versioned plan: game, source snapshot, scope, filters, network policy, output root, decoder choices and failure policy. Give it a stable digest.
- [ ] Add public iterators over **physical index rows**, bundle records and packed directory rows. Preserve row ordinal, original path bytes if available, path hash, bundle ID, offset and size. Do not re-look up rows by hash.
- [ ] Reconcile directory names to file rows. Retain aliases, ambiguous matches, unmatched names and hash-only rows. Use stable synthetic output names when necessary; never invent an original path.
- [ ] Walk live GGPK entries by record identity and parent link, not only the name-keyed tree. Scan loose files, disk indexes and embedded indexes independently. Distinguish identical copies from conflicting sources; do not silently prefer one.
- [ ] Persist inventory and discovery issues incrementally in a disk-backed store (proposed: SQLite). Use `(source ID, record kind, source-local locator)` as identity, not path or content digest. Use source-relative path bytes for loose files, GGPK offsets/entry ordinals and index row numbers for archive members.
- [ ] Record expected counts from source structures independently of inserted rows. Log missing references, invalid spans, traversal failures and uncertainty. Seal the inventory before writing payloads and detect source changes through final verification.
- [ ] Add an offline **Analyze** operation: counts and bytes by source, bundle, availability, extension and locale; estimate extra space, temporary storage and file count. Show unknown estimates explicitly.

#### Lossless representation and snapshot consistency

- [ ] Encode path hashes as exactly 16 lowercase hexadecimal digits in portable records and eight big-endian bytes in SQLite. Retain the hash algorithm and seed. Never pass an unsigned hash through a signed SQLite integer or JSON floating-point number. Store SHA-256 separately as 64 lowercase hex digits.
- [ ] Specify signedness and bit width for typed fields. Encode wide integers as typed decimal strings when a consumer cannot represent them exactly. Preserve raw floating-point bits for lossless projections, including signed zero, NaN payloads and infinity. Flag lossy presentation formats explicitly.
- [ ] Test round trips through the inventory, manifest and readers at `0`, `2^53−1`, `2^53`, `2^63−1`, `2^63` and `2^64−1`, plus leading zeroes, signed minima and exceptional float values. Retain separate row IDs even when hashes coincide.
- [ ] Prefer a read-only immutable snapshot. For live roots, capture stable file identity, size and high-resolution modification time, bind reads to opened handles, compare paths and handles before/after each container and re-enumerate roots at the end. Pin content digests for files used across multiple passes; timestamps alone are not proof.
- [ ] Record consistency evidence as immutable, revalidated live, changed or indeterminate. Never claim point-in-time atomicity from a live scan. If consistency cannot be established, retain recovered bytes but withhold a verified verdict. Detect patching, additions, removals and same-path replacements; invalidate the affected run and require a new analysis rather than mixing revisions.
- [ ] Test a game update during extraction, a same-size replacement with restored timestamps, removal during a read and resume after patching. None may silently pass.

**Exit:** reproduce index row totals above for unchanged inputs. A fixture with
same-path loose/GGPK/bundle entries, duplicate hashes and unnamed rows retains
every occurrence. A broken directory cannot produce a clean scan.

<a id="phase-2"></a>

### 2. Preserve originals and make jobs recoverable — depends on 1

- [ ] Read each occurrence by its source locator, not a fallback path. Group by bundle and offset, bound open handles, decompressed chunks and queued work. Stream large loose files and GGPK payloads instead of materializing whole containers in memory.
- [ ] Allocate reversible paths under separate source namespaces. Handle traversal, absolute paths, invalid encodings, reserved names, length limits, case/Unicode collisions and symlink redirection. Use an ID-based fallback with the original name retained in the manifest.
- [ ] Write to a new destination, stage each file, compute SHA-256 and byte count from source bytes, validate expected size and atomically publish without clobbering. Preserve zero-byte files. Never substitute converted data.
- [ ] Persist a single-writer job journal with pending, running and terminal states. Support cancellation, resume after a crash, retry by failure category and cleanup of owned temporary files. Revalidate snapshot, plan and prior outputs before reuse; reject incompatible resumes.
- [ ] Distinguish absent bundles from corrupt data, permissions, source drift and disk-full errors. Strict mode stops with pending work visible; best effort continues and reports every failure. Neither may turn omissions into success.

#### Destination preflight and isolation

- [ ] Resolve real paths and filesystem identities before opening outputs. Detect overlapping inputs. Keep the journal and acquisition cache outside the export tree; permit only job-owned temporary files for same-filesystem staging. Forbid output inside or above any source or active installation, including via symlinks or junctions. Recheck at write time.
- [ ] Lock the destination across jobs and processes. Recover a stale lock only after confirming ownership and that the writer is gone. Keep a journal of owned paths; cleanup must not remove unrelated files or follow substituted links.
- [ ] Probe the actual destination for case/Unicode behavior, filename and path limits, maximum file size, hard-link support and safe atomic publication. If the required guarantees are unavailable, offer a compatible layout or fail before writing.
- [ ] Budget allocated blocks and directory overhead, inodes where measurable, temporary files, verification workspace, journal growth and a configurable free-space reserve per volume. Recheck while running; checkpoint and pause before exhaustion. Show unknown limits rather than reporting them as unlimited.
- [ ] Define crash durability: flush completed file data and directory entries where supported before marking results durable. Recover by reconciling on-disk files with the journal; distinguish atomic visibility from survival after power loss.

**Exit:** export and byte-compare a mixed-source fixture. Kill the worker between
file publication and journal commit; a resumed run reconciles the file without
overwriting unrelated data and yields the same records and digests as a clean run.

<a id="phase-3"></a>

### 3. Publish and independently verify the manifest — depends on 1–2

- [ ] Keep the mutable job journal separate from the final, portable export. Publish `manifest.json` last, referencing hashed, deterministically ordered, streamable inventory/result shards (e.g. JSON Lines). Retain failure reports for incomplete runs.
- [ ] Include format/tool versions, plan and inventory digests, source evidence, scope, counts and bytes by status, discovery errors and shard digests. For each entry retain ID, locator, original name/aliases, expected size, availability, selection, raw result, output path, actual size, SHA-256 and reason/error when applicable.
- [ ] Enforce exactly one outcome per inventory ID. Compare **sets**, not just totals; reject duplicate IDs, missing rows, unplanned outputs, unsafe manifest paths, mismatched sizes and unsupported manifest versions. Reject incomplete scans even when known counts balance.
- [ ] Provide standalone offline verification without a game install: rehash shards and every artifact, check declared paths and reconcile the inventory. Offer source-backed verification to re-enumerate the pinned inputs and compare source bytes independently. Report which check ran.
- [ ] Print a manifest digest that can be retained separately. Hashes prove internal consistency, not publisher authenticity or that an unavailable source was fully scanned. Accept a trusted external digest for tamper checks.
- [ ] Return nonzero on incomplete requested scope, failed verification or requested decode failures. Report preservation, indexed coverage, decoding and verification separately in the CLI and TUI.

#### Portable contract and verification evidence

- [ ] Before implementing writers, publish versioned JSON Schemas for the plan, top-level manifest, inventory shards, outcome shards and verification report. Validate structure and cross-record invariants. Include valid, invalid and previous-version fixtures.
- [ ] Define canonical UTF-8 serialization, key and record ordering, UTC timestamps, relative paths, reversible encoding for non-UTF-8 names, hash encodings, stable status/error codes and digest scope. Exclude machine-local roots, credentials and volatile timestamps from portable content identity. Record PyPoE version, Git revision when available, decoder versions and schema fingerprints.
- [ ] Specify migration rules. Preserve original manifests and hashes; migrate into a new version with provenance. Reject unsupported versions and unknown required fields rather than guessing. Keep the final manifest immutable; subsequent verification writes a separate report bound to its digest, never a self-referential hash.
- [ ] Record each check's method, evidence, coverage and result (`passed`, `failed`, `unavailable`, `not run`, `not applicable`). A missing trusted reference cannot count as a successful authenticity check.

| Check | Evidence required |
| --- | --- |
| Structure | Validate container headers, chunk lengths, decoded size against the index, checked offsets and bounds. Diagnose unexpected overlaps; retain legitimate shared spans and their distinct IDs. |
| Source integrity | Compare with trusted reference digests where available, including GGPK file hashes only when their semantics are established. Distinguish trusted prior evidence from a checksum computed on first read. Preserve corrupt containers with diagnostics. |
| Extraction | Compare the stored artifact's re-read size and digest with those computed from the exact selected source span. For source-backed checks re-read the pinned source independently. |
| Manifest | Validate schemas, shard digests, output containment, artifact hashes and any separately supplied trusted manifest digest. |
| Inventory | Reconcile source counts and ID sets against the sealed scan, including unresolved coverage errors. Re-enumerate when source-backed verification is requested. |
| Decoding | Validate layouts, record counts, field types, references and round trips where supported. Report failures independently of byte preservation. |

Required accounting for each source and the whole run:

```text
inventory IDs = selected IDs + explicitly out-of-scope IDs
selected IDs  = preserved + unavailable + failed + pending
```

Each sum is a disjoint partition. Cancellation leaves unfinished entries pending.
A **verified complete** verdict for the named scope requires a sealed, reconciled
scan, established snapshot consistency, no unresolved coverage errors, every
required original preserved, no pending work and successful verification of all
required original artifacts. A known source integrity failure blocks a clean
verdict even when a corrupt container was copied faithfully. Where trusted source
hashes are unavailable, qualify the result as verified **against the supplied
source**, not authenticated by the publisher. Standalone verification can confirm
the package and display the recorded source verdict, not establish a fresh
source-backed verdict. An optional decode failure does not invalidate preserved
bytes. A missing or corrupt declared derivative still fails its own artifact check.

**Exit:** removing one row, duplicating another, altering one byte, omitting a
shard or adding an unexpected payload is detected. A second machine can check
an export offline. Re-scanning the fixture catches an omitted source record even
if the exported manifest was regenerated to look internally consistent.

<a id="phase-4"></a>

### 4. Ship the offline CLI and TUI workflow — depends on 1–3

- [ ] Provide shared operations for analyze, start, status, cancel, resume, retry and verify. Keep progress events separate from payloads; do not parse human console output or pump raw files through preview pipes.
- [ ] Add **Export Everything** to the TUI: choose game(s) and sources → analyze → review scope, missing data and space → choose destination → confirm → monitor → verify. Default to no downloads. No wiki publishing, account credentials or preview required.
- [ ] Show byte/file progress, current source, errors, remaining work and per-game verdicts. Allow reopening jobs after restart, inspecting failures and exporting a report. A cancelled job must never look complete.
- [ ] Add paginated **Game Files** browsing backed by the inventory, path/extension/status filters, recursive selection and select-all without loading millions of widgets. Display raw and decoded availability separately.
- [ ] Remove preview eligibility as an export prerequisite. Keep previews bounded and allow large and empty tables, multiple selections, JSON options and optional Parquet via file-based jobs.

#### Screen and control checklist

- [ ] **Game Files:** lazy directory tree and paged results with original name/path, extension, size, source, locale, availability and decode status. Search filenames, full paths, extensions and globs; distinguish one file, recursive folders, all filtered results and the entire inventory. Show a selection count and estimated bytes before acting.
- [ ] **Keyboard controls:** offer `/` search, `Space` toggle, `A` select all matches, `E` export and `D` review missing downloads. The last action opens a confirmation, never an implicit fetch. Provide equivalent visible actions and keep browsing offline.
- [ ] **Tables:** reconcile schema names with installed and indexed files. Distinguish known, unknown, mismatched and schema-only entries from local, missing-bundle and absent states. Offer exact physical paths, one/all locales, multi-select, all known tables and all physical tables as different choices.
- [ ] **Preview:** sample a bounded number of rows (e.g. the first 50) without rendering the entire table as JSON first. Test a valid empty table, an oversized row and a 500 MB table. A failed preview must still allow raw export.
- [ ] **Export Manager:** queue multiple jobs with configurable worker and I/O limits, pause at checkpoints, resume, cancel, retry failed entries and inspect detailed logs. Show queued/running/paused/completed/incomplete states, byte and file totals, throughput, remaining work and verification status. Offer `P` pause, `R` resume, `C` cancel, `L` logs and `Enter` details.
- [ ] **Destination conflicts:** offer a new directory, verified resume of the same job or cancellation. Never silently replace, rename or skip existing files. Report the actual output location and collision mapping.

#### Verification dashboard, reusable profiles and history

- [ ] Show game, build, snapshot, scope and verification mode. Break down expected, discovered, unaccounted, preserved, unavailable, failed and pending IDs by source and record kind. Never compare a total including containers with a count of logical rows alone.
- [ ] Display the phase 3 checks, trust evidence and per-format decoded/unsupported/failed totals independently. Link each count to affected entries and exportable diagnostics. Summarize both games without averaging away a failure.
- [ ] Apply the following headline statuses in order. Preserve all underlying flags, including simultaneous errors. Never label an unverified, running, paused or cancelled job complete.

| Status | When to show it |
| --- | --- |
| Verification failed | A required integrity check failed, including source drift or a mismatched artifact. |
| Unknown coverage | Discovery or consistency evidence is insufficient to know what should be present. |
| Incomplete | A required entry is missing, failed or pending. An Everything request remains incomplete even if the local subset passes. |
| Complete locally | A local snapshot passed but the index is incomplete or unavailable. Show indexed coverage separately. |
| Verified complete — named scope | All phase 3 conditions pass for that scope. A verified selection is never a full-client claim. |

- [ ] Offer named export presets for either game, both games, all tables to SQLite, wiki data, artwork, language sets and comparisons. Create, edit, duplicate, delete, import, export and run portable profiles through CLI and TUI. Store filters, formats and policy, not secrets or implicit network consent. Resolve roots locally and validate before each run.
- [ ] Reopen, repeat, resume and compare jobs; filter failures by category, copy equivalent CLI invocations and open the output folder. Redact personal paths and sensitive settings in shareable diagnostics. Clearing history must not delete snapshots, outputs or active checkpoints.
- [ ] Add bounded, optional previews: paginated DAT grid, expandable JSON, encoding-aware text, binary hex/ASCII, resolved DDS and PNG/WebP images, audio metadata and optional playback, graph neighbors, parsed templates and unknown-file headers, sizes and hashes. Use text fallbacks when graphics or codecs are unavailable.

#### Export Everything wizard

1. Select PoE 1, PoE 2 or both. Review each build, root and index identity independently.
2. Select scope. **Everything** includes all original files, including unclassified assets. Category controls cover known/unknown DATs, metadata, translations, passive/atlas graphs, art, audio, models, animations, shaders, terrain and other files. Deselecting originals switches to **Selection**.
3. Choose optional projections and packages independently: tables, artwork, translations, wiki drafts, Lua modules and the formats below. For preservation jobs, original bytes, reversible paths, checksums, manifest and resumable checkpoints stay enabled. Allow derived-only jobs, but never label them complete originals.
4. Review strict or best-effort behavior, destination and network policy. **Analyze** shows local, missing, unsupported and unreadable counts, free space and estimates per game. Offer the phase 5 download review only when online; after acquisition, recalculate before confirmation.
5. **Start export** queues the reviewed plan. Open the manager, then show per-game verification and reports with a path to retry failed entries.

#### CLI parity and output layout

Illustrative **proposed** interfaces, not commands available today. Preserve the
existing [table CLI](../guides/export.md#read-tables) and distinguish file
extraction from a verified combined run. The two-game form requires separately
configured, pinned sources and must not silently download anything.

```text
pypoe file extract --game 1 --all --output-dir poe1
pypoe file extract --game 2 --all --output-dir poe2
pypoe build download --game 2 --patch 1.0.0.2.8 --profile complete
pypoe table export --game 2 --all --format sqlite -o poe2.db
pypoe game export --game both --everything --output-dir exports
```

Use a new `exports/poe1/<build>/` or `exports/poe2/<build>/` per run. Disambiguate
unknown builds and repeat runs with a snapshot/run ID. Suggested per-run tree:

```text
manifest.json                 final report and shard digests
records/                      inventory, outcomes and diagnostics
raw/<source-id>/              original hierarchy or reversible ID paths
decoded/game.db               optional queryable game database
decoded/{schemas,tables}/     layouts and per-locale table files
decoded/{metadata,translations,graphs,assets}/
derived/{wiki,lua,packages}/  separately attributed products
```

Keep mutable job state outside this tree. Archive packaging must not recursively
include itself or invalidate the manifest it packages.

**Exit:** run the same offline plan from CLI and Textual for each game and
compare inventory IDs, outcomes and hashes. Verify no network activity, a
responsive UI, cancellation/restart and useful diagnostics on partial caches.

<a id="phase-5"></a>

### 5. Acquire missing bundles by explicit consent — depends on 1 and 4

- [ ] Extend build planning with separate **default dependencies**, **selected assets** and **all indexed bundles** profiles. Keep existing defaults and label cache verification by profile. Compute the full set from bundle records, not schemas or named files.
- [ ] Deduplicate bundle requests, pin game/build/index digest, preflight storage, show transfer estimates or unknowns, and require explicit network confirmation. Honor offline mode at the service boundary. Never guess a CDN build from an unidentified local install.
- [ ] Download to a dedicated cache, not the installation. Reuse verified bundles, validate container structure and member bounds, record digests, checkpoint, retry and resume. Reject a changed index; report unavailable historical assets instead of substituting latest.
- [ ] After acquisition, re-analyze and seal a new source snapshot before export. Show the difference from the original plan; never silently change the inventory of an in-progress job.

#### Download profiles

Each profile below is a separate deliverable. Expand matched files to their
required bundles and show both counts; bundle granularity may fetch extra files.
Only **Complete client assets** should claim full index coverage after verification.

- [ ] **Minimal:** index and minimum dependencies for the selected browser; no automatic asset downloads.
- [ ] **Tables:** all discovered DAT variants, including unknown schemas and localized paths.
- [ ] **Structured data:** tables, metadata, translations and graph dependencies.
- [ ] **Wiki data:** dependencies of selected wiki exporters, with current default dependencies retained as a compatibility preset.
- [ ] **Artwork:** textures, icons and UI artwork, including referenced source images.
- [ ] **Audio:** dialogue, music and sound effects.
- [ ] **Models:** meshes, materials and animation files.
- [ ] **Localization:** every discovered language and language-specific file.
- [ ] **Custom:** selected records, directories, extensions and glob patterns.
- [ ] **Complete client assets:** every indexed bundle, including unclassified content and bundles with no resolved filenames.
- [ ] In Game Data, show total, already verified and remaining download bytes, bundle counts, available space, estimated extraction size and validation progress. Support pause, cancel, resume and retry. Never present uncompressed index sizes as network transfer sizes.

**Exit:** a simulated missing-bundle run changes from incomplete to verified
only after confirmed acquisition and re-analysis. Offline, unavailable and
mismatched-build cases remain explicitly incomplete. No unrelated downloads.

<a id="phase-6"></a>

### 6. Add optional decoded outputs — depends on 2–4, not on downloads

- [ ] Run decoders against **preserved bytes** in a separate output tree. Record input IDs and digests, dependencies, decoder/schema versions, settings, artifact hashes and outcome (`not requested`, `unsupported`, `decoded`, `failed`).
- [ ] Start with DAT JSON and optional Parquet for both games. Discover physical variants and all locales without language fallback or schema-key collisions. Report missing schemas and incompatible layouts; do not infer success from a matching name.
- [ ] Adapt existing metadata, translation, graph and DDS readers. Preserve original aliases and unresolved references. Expose specialized wiki exports as derived views with provenance, not as evidence of client coverage.
- [ ] Prioritize further decoders by the manifest's unsupported-format report. SQLite/CSV/JSONL data projections, media conversion and richer resource screens are enhancements, not blockers for full preservation.

#### Table diagnostics and unknown schemas

- [ ] Provide raw binary export, bounded hex view, size, digest, validated header fields, schema diagnostics and a report of undecoded files and fields.
- [ ] Allow explicit trusted custom schemas, recording source and digest. The current [local schema loader](../../pypoe/game/schemas/__init__.py) executes Python: never auto-load code found in client data. Keep experimental column inference opt-in, marked unverified and separate from authoritative layouts.
- [ ] Test an indexed known table without a local bundle, an unknown local file, an incompatible schema, a layout absent from the build and two localized files with the same logical name. Give each a distinct status and next action.

#### Output format backlog

Prioritize original bytes, JSON, Parquet and SQLite. A writer must state which
record types it accepts and report unrepresentable values rather than silently
coercing them. Each requested output gets its own outcome and digest.

- [ ] **Raw/original:** default for every preservation job, independent of parsing, with optional derived outputs alongside it.
- [ ] **JSON:** pretty or compact, header plus rows or named objects, optional ASCII escaping, combined document or separate files per table/locale.
- [ ] **Parquet:** typed files per table and locale, optional PyArrow checks and staged publication.
- [ ] **SQLite:** a queryable `game.db` per game/build, with schema metadata, source IDs, locale and row indexes. Document nested values and reference joins. This is separate from the internal inventory database.
- [ ] **JSON Lines:** stream records for large datasets, separate from the manifest shards.
- [ ] **CSV and TSV:** explicit escaping, headers, null representation and documented encoding of arrays and nested values.
- [ ] **Wikitext and Lua:** individual drafts or split pages/modules, collision checks and separate artwork directories.
- [ ] **DDS, PNG and WebP:** distinguish untouched source, resolved texture and pixel conversion; record which alias or atlas supplied the pixels.
- [ ] **Graph JSON:** stable node IDs, coordinates, connections, root information where present and unresolved edges.
- [ ] **ZIP and TAR:** optional portable packages with manifests and verified extraction tests. Support large archives and account for temporary storage.

#### Generic resource readers and conversions

- [ ] **OT and IT:** browse object and item templates as source and parsed JSON. Where supported, expose inherited components, referenced files and related DAT rows with provenance; flag cycles and missing references.
- [ ] **IDL:** expose virtual texture paths, source images and region coordinates. Link to extracted artwork where available.
- [ ] **Stats and language:** export stat descriptions, translations, translation quantifiers and stat filters for every locale. Preserve original language paths without English substitution.
- [ ] **Graphs:** adapt both games' passive graph readers for passive, atlas and league graphs where supported. Validate links and distinguish unsupported variants from empty graphs.
- [ ] **Art:** support bulk icons, textures, covers and UI assets. Keep game-derived assets separate from optional CDN or wiki materials.
- [ ] **Audio:** preserve dialogue, music and effects now; add playback or conversion only for validated formats.
- [ ] **Models and animations:** preserve meshes, materials and animation files now; track format-specific parsers and conversion tests separately.
- [ ] **Shaders, terrain and unknown formats:** include by default as originals; group unsupported records by extension, count and bytes to guide decoder work.

#### Game-aware resource browser and specialized exporters

Use the [CLI selectors](../../pypoe/cli/commands/export.py) and [CLI reference](../../pypoe/tui/reference.py)
as starting points, not proof of working TUI forms. Register supported games,
build requirements, source type, filter combinations, output formats and side
effects for each resource. Validate requests rather than executing arbitrary
command strings. Expose both games wherever supported; do not imply that a
resource absent from one specialized exporter is absent from the raw inventory.

- [ ] **Shared controls:** search, preview, multi-select, export all, names, exact IDs, row ranges, regex filters where supported, single/split destinations, image options and actionable dependency errors. Show only applicable game-specific actions and test switching games and builds.
- [ ] **Base items:** both games, variants, class name/ID filters, localized output, bulk drafts and art.
- [ ] **Uniques:** bundled or user-selected PoE 2 snapshot, aliases, variants, bulk wikitext/Lua and clearly labelled provenance. Add PoE 1 and build-derived unique records where supported by evidence; explicitly report fields not available from client data. Never present the PoE 2 snapshot as PoE 1 data.
- [ ] **Gems:** PoE 1 skill/gem selection and PoE 2 search, source inspection, bulk drafts, audits, artwork and packages with manifests. Require separate consent to fetch missing art.
- [ ] **Skills and granted effects:** searchable records, exact selection, related effects and artwork for both games where available.
- [ ] **Modifiers:** domain, generation type and supported game-mode filters, including PoE 1 modes.
- [ ] **Passives:** both games, alternate skills, linked graph data and artwork.
- [ ] **Areas and monsters:** distinct searchable browsers and bulk export by name, ID or row for both games.
- [ ] **PoE 1 specialties:** masteries, incursion rooms, map items, map series and atlas nodes, with applicable series filters and artwork.
- [ ] **PoE 2 specialties:** ascendancies and the offline release batch, including summary-only mode, page directory, manifest and failure report. No publishing.
- [ ] **Lua modules:** game-specific module picker, file or directory as required, related artwork and multi-module validation.
- [ ] **Parity tests:** for each supported route compare the validated TUI request, output and failure handling against the CLI on the same source. Document any remaining CLI-only options and why.

**Exit:** unknown formats, a broken decoder, an empty table and two locales of
one table all retain verified originals and distinct, accurate decode outcomes.

<a id="phase-7"></a>

### 7. Reuse unchanged content and restore snapshots

The inventory identifies **occurrences**; the content store identifies **bytes**.
Never merge records merely because two files share a digest. A new build gets a
new inventory, even if it reuses every payload from the previous build.

- [ ] Offer full directory exports and an optional immutable content store (`objects/sha256/<prefix>/<digest>` with manifests under `snapshots/<game>/<snapshot-id>/`). Record the layout, object dependencies, logical bytes and actual allocated bytes.
- [ ] Compare the new inventory with a verified baseline. Report new, changed, unchanged, removed and possible renamed entries before starting. Never infer unchanged content from a path, offset, timestamp or row ID. Reuse only verified matching digests or an unchanged verified container and identical member span. Read and hash when evidence is insufficient.
- [ ] Extract only changes where reuse is proven. Recompute derived artifacts when an input, dependency, schema, decoder version or option changes. Record deletions in the comparison, never by editing an older snapshot.
- [ ] Deduplicate verified bytes within and across builds and games. Publish objects atomically; do not expose mutable hard links to shared data. Keep objects referenced by snapshots and active jobs. Preview unreachable objects and require explicit consent plus a locked reachability recheck before cleanup.
- [ ] Give each snapshot a complete manifest, not a chain of deltas. Verify it without reading an earlier manifest. A store-backed snapshot still requires its objects; provide a standalone export that copies every referenced object and verifies the result before transfer.
- [ ] Restore one file, a directory or a whole snapshot into a new destination. Reconstruct the original hierarchy where safe, otherwise preserve reversible mappings and report conflicts. Restore GGPK and bundle containers from preserved bytes, not reconstructed member data. Verify each restored digest independently.

**Exit:** compare an incremental result with a fresh export of the same target
build. Inventory and byte digests must match. Test a renamed file, repacked
bundle, unchanged file with changed metadata, missing object and interrupted
cleanup. Restore the standalone copy on another filesystem without the previous
snapshot or shared store. A corrupt shared object must flag every affected run.

<a id="phase-8"></a>

### 8. Compare builds and analyze patches

- [ ] Add **Build Comparison** in the TUI and CLI. Select two verified snapshots of the same game, show exact build identities, scopes and languages, and compare offline without installed clients. Flag unknown or incomparable coverage rather than counting missing scans as removals.
- [ ] Compare original paths and content digests independently from container layout. Separate added, removed, changed and unchanged files from repacking and possible renames. Do not assign a unique rename when several identical files are candidates.
- [ ] Compare table layouts before comparing rows. Use validated stable record keys where available; distinguish reordered rows from field changes. Report ambiguous matches, unknown columns, changed types, differing decoder versions and incompatible schemas explicitly.
- [ ] Include translation changes by locale, artwork and other asset hashes, table/record/field differences and unresolved dependencies. Offer a paged browser, a readable report and machine-readable JSON or JSON Lines with both manifest digests and comparison settings.

**Exit:** a container-only repack produces zero logical content changes. A row
reorder, changed field, language-only update, deleted asset and partial baseline
produce distinct outcomes. Repeating the comparison yields the same findings.

<a id="phase-9"></a>

### 9. Explore schemas, relationships and searchable data

- [ ] Maintain versioned schemas for historical and current builds of both games, with compatibility ranges, reviewed updates, provenance, fingerprints and explicit overrides. Report exact, fallback, incompatible and missing layouts separately. A fallback is not verified by name alone.
- [ ] Add a **Schema Explorer** for fields, widths, fixed/variable layout, signedness, enums, references and unknown columns. Compare versions and export JSON definitions and documented SQLite DDL. Report names matched, layouts validated, tables/rows decoded, failures and undecoded fields with separate denominators.
- [ ] Re-decode preserved originals offline after a schema update into a new derived result referencing the immutable source manifest. Do not mutate historical outputs or require a new game download.
- [ ] Browse forward and reverse references, retaining raw IDs and row numbers. Identify dangling or ambiguous targets, limit traversal depth, detect cycles and export relationship graphs or SQLite relationship metadata. Enforce database foreign keys only where mappings are validated.
- [ ] Extend global search to original and virtual paths, file hashes, extensions, metadata IDs, asset references, schema/table/column names, values, item and skill names, translations, and unsupported records. Support exact queries, globs and bounded regular expressions.
- [ ] Keep large content search opt-in. Maintain a persistent, rebuildable index keyed by snapshot, locale, schema and decoder fingerprints. Show search coverage, allow cancellation and paging, and invalidate stale results without modifying preserved data.

**Exit:** follow a reference in both directions, handle a cycle and a missing
target, and search localized values across two builds without leaking results
between them. A new schema can decode a previously unknown table from archived
bytes while the original manifest and payload hashes remain unchanged.

<a id="phase-10"></a>

### 10. Qualify performance, portability and recovery

Apply these constraints as each phase is built. The numbers below are proposed
benchmark targets, **not measured capabilities**. Record hardware, filesystem,
source type, caching conditions, concurrency and tool version with each run.

| Scenario | Initial target and evidence |
| --- | --- |
| Large inventory | At least 10 million rows per build; aim for peak inventory process RSS below 1 GiB. Measure separately from worker and UI memory. |
| Large payloads | Exercise at least 1 TiB aggregate and an individual file over 4 GiB on a capable filesystem. Test both byte offsets and actual streamed I/O; distinguish simulated capacity from real throughput. |
| Responsiveness | No extraction on the UI event loop. Throttle progress events, measure input latency, and test cooperative pause and cancellation during long reads. |
| Recovery | Resume verified outputs without needless extraction; record bytes read to revalidate separately from bytes rewritten. |
| Storage | Benchmark HDD and SSD separately. Record throughput, I/O patterns, file handles, CPU, peak memory, temporary space and final allocation. |

- [ ] Add streaming reader APIs and bounded chunk eviction. The current [bundle reader](../../pypoe/game/storage/bundle.py) caches decoded chunks and joins multi-chunk spans. Process chunks incrementally, group by bundle and offset for sequential I/O, and release each finished bundle.
- [ ] Batch inventory writes, bound queues between readers, decoders and writers, and cap open files. Expose configurable CPU, memory, concurrency and I/O limits. Exercise slow writers and millions of tiny files without unbounded pending tasks.
- [ ] Run portable fixtures on Linux, Windows and macOS. Cover loose, standalone GGPK, Steam, bundle-only, downloaded cache, partial, mixed and read-only sources. Record unsupported combinations and reasons, not silent test skips.
- [ ] Exercise case-sensitive and insensitive filesystems, Unicode normalization, long names, Windows-reserved names, network mounts, no hard links, insufficient inodes, low space and unavailable atomic publication. Verify safe fallback or explicit refusal.
- [ ] Inject process kills and simulated power loss during scan, download, write, rename, journal commit, manifest publication and verification. Include disk exhaustion during payload and manifest writes, permission loss, stale locks and competing writers.
- [ ] Inject corrupt indexes, truncated bundles, invalid GGPKs, missing decompressors, malformed paths, hash mismatches, missing sources, live updates, interrupted downloads, unsupported schemas and decoder crashes. Preserve readable originals and precise failure reasons.
- [ ] Test corrupted job databases and incompatible journal versions after upgrades. Refuse unsafe resume; offer read-only diagnostics and a new scan with verified reuse. Never discard the original evidence automatically.

**Exit:** publish benchmark results and a platform/failure matrix for shipped
features. Record target misses and mitigation. No injected failure may produce a
false verified result, damage a source or overwrite an unrelated file.

## Release checklist

- [ ] **Offline CI:** synthetic fixtures for both games, mixed storage, missing/corrupt archives, duplicate/ambiguous names, unsafe paths, zero bytes, localization, unsupported formats, source mutation and output tampering. No game downloads required.
- [ ] **Recovery:** interrupt during scan, extraction, publication, verification and download. Test full disk, permission denial and stale locks. Resume or fail explicitly; no false success.
- [ ] **Scale:** exercise a multi-million-row inventory with bounded job queues and paged UI. Record peak memory, handles, time, disk use and throughput. Confirm memory does not grow with total extracted bytes.
- [ ] **Real sources:** run opt-in checks on both partial caches and a complete source for each game. Independently compare row counts, source hashes and restored files. Keep reports, not game assets, in test evidence.
- [ ] **User acceptance:** from the TUI alone, export both games, inspect missing entries, resume a job and verify the result offline. A full claim requires each game to pass independently.
- [ ] **Documentation:** publish the manifest schema, compatibility policy, scope definitions, CLI/TUI walkthrough, space requirements and recovery instructions. Keep existing table, wiki and build workflows working.

**First pull request for complete export:** define phase 1's portable row identity and hash encoding,
implement lossless bundle row iterators and a read-only inventory report, and
add synthetic reconciliation and integer round-trip tests. Reproduce the two
local baselines without fetching or extracting assets. Define the phase 3
contract before implementing manifest writers.
