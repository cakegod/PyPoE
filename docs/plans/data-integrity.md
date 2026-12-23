# Game data integrity and relationship discovery

Goal: make every exported value traceable to a build, table, row and column (plus list position), test interpretations against the entire available dataset, and surface uncertainty **before** generating wiki updates. Python can do this too. Compact native records and checked readers make repeated exhaustive passes practical without retaining a Python object graph. Measure the actual cost rather than extrapolating from one table.

## Evidence, not just successful lookups

Keep declarations separate from observations. A declared link can pass binary and range checks but still point at the wrong table. Distinguish validated constraints, independently supported interpretations, inferred candidates, ambiguity, contradictory evidence and unresolved inputs. Missing data is not an invalid reference. Never promote an inference into an exporter automatically. Preserve counterexamples and the schema version behind each result.

Validate in layers: record width, pointers, lists and UTF-16; then nulls, enums and uniqueness where declared; then foreign keys and asset coverage; then domain rules such as translation arguments and parallel arrays. Finally compare across builds. When target rows move, match stable identities on both sides and test whether source references track those moves. Unchanged row numbers alone provide little evidence. Distinguish exceptions and unused client data from violations; the client cannot establish server-side behavior.

## Delivery phases

1. **Profile both games offline.** Inventory the catalog and available DATs, missing/unreadable inputs and layout mismatches. Measure records, physical columns, unknown names, list elements, null markers, distinct values, declared links, missing targets and out-of-range references. Report the scope, runtime, peak RSS and a storage estimate, not a completeness certificate. Use native fixtures and real builds. No network or publishing.
2. **Build the graph.** Index only declared and understood relationships. Preserve source, column, list position and destination, including reverse traversal. Use compact identifiers sized from phase 1; measure actual index bytes, build time, peak RSS and forward/reverse latency against equivalent Python work. Verify round trips, duplicate links, nulls and consistency before adding incremental reuse. Expose `references` and impact queries.
3. **Evaluate discovery.** Hide known links, prune candidates by type and distributions and test historical movement on held-out builds. Measure top-one/top-k accuracy, false positives and abstention. Report evidence and contradictions, not invented probabilities. Require review of schema changes.
4. **Integrate validation.** Provide inspection, cross-version reports and opt-in preflight checks for exports. Trace issues through reverse links to affected entities and wiki drafts. Block only established, required invariants; show unresolved coverage and warnings separately. Keep publication human-approved.

This complements the [client inventory](complete-client-export.md) and [wiki workflow](wiki-updates.md); neither a complete archive nor schema inference is a prerequisite for profiling accessible records.

## Phase 1: offline developer profiler

Follow the [native setup](goose.md#local-setup-linux-x86-64) first (including the codec sources). Run against an unchanged local root, not a cache being updated. No Python or network is needed for the scan.

```bash
out=.cache/goose/integrity
mkdir -p "$out"
tools/goose build goose/bench/dat_profile.goose --offline -o "$out/profile"
"$out/profile" 1 3.30.0.9.2 .cache/pypoe/3.30.0.9.2 > "$out/1.tsv"
"$out/profile" 2 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 > "$out/2.tsv"
awk -F '\t' '$1=="summary" || ($1=="column" && ($11 || $13))' "$out/1.tsv"
tools/goose-test verify goose/tests/profiling.goose
```

This is a research tool, not a pass/fail export gate. The first pass opens English/default candidates using normal source precedence, collecting row bounds without retaining decoded tables. The second reopens each successful table, checks its layout and count again, and profiles one physical column at a time. This does **not** fingerprint the bytes between passes. `build` identifies the requested game, patch and layout digest, not a verified content snapshot. Manifest/folder build conflicts are rejected.

Read the tab-separated records by first field. Require successful exit and a final `end` record (opened tables, catalog size); findings do not themselves fail the process.

- `uncatalogued`: DAT path from the bundle directory outside the candidate set. Counts paths, not distinct tables. Not a recursive inventory of loose, localized, hidden or hash-only files. Some files use other formats.
- `table`: name, status (`ok`, `missing`, `unreadable`, `bad_layout`), selected path, rows (-1 if unavailable). Missing means no candidate found, not necessarily a missing bundle or an error in the game.
- `column`: table, name, encoding, link status, target, non-null values, nulls, distinct non-null values, empty lists, malformed reads, checked references, out-of-range references, first out-of-range row, element, value, target row count. Locations are zero-based, scalar element 0; -1 denotes absent location/bound. The invalid count disambiguates a raw -1 value. Lists count individual elements. Distinct keys use validated UTF-16 content, the first reference word or the scalar bytes (floats are bitwise). Null markers follow the existing reader. A broken list counts one malformed read, not an invented number of elements.
- `row` checks declared direct zero-offset row indices only. `indirect` (named keys or nonzero offsets), `unavailable` (no readable target), `unbound` (reference encoding without target) and `none` have no bounds check. In-range does not establish semantic correctness.
- `summary`: label/value pairs over opened tables. `unknown` is the literal `Unknown` prefix, not every uncertain meaning. `cells` counts row × column slots, `elements` includes readable null list elements, `declared` counts columns with a target. Distinct counts remain per column, not global.

### Baseline on local caches, 2026-12-23

| Metric | PoE 1 3.30.0.9.2 | PoE 2 1.0.0.5.3 |
|---|---:|---:|
| Catalog tables opened / total | 962 / 999 | 1,096 / 1,398 |
| Missing / unreadable / bad layout | 31 / 0 / 6 | 302 / 0 / 0 |
| Uncatalogued indexed paths | 15 | 11 |
| Rows | 575,946 | 544,273 |
| Physical columns / Unknown-prefixed | 7,620 / 1,712 | 8,811 / 2,154 |
| Row × column slots | 13,550,497 | 12,022,574 |
| Non-null values / nulls | 11,284,662 / 1,012,699 | 9,184,798 / 1,134,245 |
| List elements / empty lists | 1,820,497 / 2,142,608 | 1,066,081 / 2,157,496 |
| Malformed reads in opened tables | 0 | 0 |
| Declared columns: row / unavailable / indirect | 2,121 / 10 / 7 | 2,491 / 10 / 4 |
| Non-null values with unavailable targets | 228 | 0 |
| Unbound columns / non-null values | 129 / 7,448 | 239 / 16,792 |
| Row indices checked / outside bounds | 1,744,431 / 12 | 1,122,761 / 0 |
| Final scan elapsed / peak RSS (KiB) | 3.26 s / 172,568 | 3.05 s / 269,000 |

Measured with `goose/bench/measure.c`, including directory discovery, two reads and TSV output. Initial runs took 3.34 s / 172,552 KiB and 9.53 s / 269,036 KiB. Cache state matters. Both passes of the experiment agreed on common report fields. Counts matched ten independently extracted DAT headers. This new workload has no previous native implementation. At 16 bytes per valid direct edge, raw payload alone would be about 26.6 and 17.1 MiB respectively, excluding offsets, reverse indexes, metadata and build scratch. The PoE 2 scan already exceeds 256 MiB peak; measure directory decoding separately before setting a graph memory budget.

**PoE 1 investigations, not automatic fixes.** Upstream PyPoE extraction and independent little-endian reads confirmed the words and target sizes:

- `AtlasInfluenceData.Keys1`, row 16 element 0: 10,767,483,011,087 vs 34 `MonsterPackCounts` rows. Check element encoding as well as target.
- `NecropolisCraftingMods.CraftingItemType`: 11 values (714–722, 788, 789), starting at row 143, vs 29 `NecropolisCraftItemTypes` rows. They fit `NecropolisCraftBases` (790 rows), which is a hypothesis only. The separate plural field passed its bounds checks.
- Schema width → observed stride in bytes from the first DAT marker: `AtlasThreadTiers` 85→93, `AtlasThreadTypes` 136→152, `CustomAddModCurrency` 86→108, `EndgamePlayerHideoutRewards` 55→56, `HideoutDoodads` 156→157, `MapDevices` 110→126. Do not assume new bytes are appended. All 228 non-null unavailable-target values point into three of these rejected tables.

Next: investigate these contradictions, account for unavailable catalog entries and extend coverage to named-key links before treating the graph as authoritative. The native fixtures are new checks, not replacements for Python migration cases.

## Paused after the initial phase 1 baseline (2026-12-23)

No schema changes were applied. Resume from the saved findings above, not from assumptions about their causes:

1. Locate the changed bytes in all six PoE 1 layouts before correcting field positions.
2. Test the 12 out-of-range references against related records and historical versions. Do not select a target on range alone.
3. Classify the 333 missing candidates (31 + 302) separately from the 26 uncatalogued indexed paths.
4. Check the 11 indirect relationships with their declared key/offset semantics.
5. Extend profiling with ranges, frequencies, constants, sentinel patterns and competing interpretations. Preserve ambiguity for the 368 unbound reference columns (24,240 non-null values).
6. Re-run the baseline and review the evidence before phase 2 graph construction.

## Phase 1 resumed: PoE 1 schema evidence (3.30.0.9.2)

Independent extraction and inspection of all rows supported these **PoE 1 only** deviations from dat-schema v7 (createdAt 1798027214). Recheck them when importing another schema. No older PoE 1 client was available to date the changes.

- `AtlasInfluenceData.Keys1`: the only populated list starts at payload offset 904, count 1; row 17's monster pack list starts at 908. The first four bytes are 15. A 16-byte foreign row consumes the next list. Retain the integer without assuming an index or a target.
- `NecropolisCraftingMods.CraftingItemType`: all 31 non-null values correspond to `NecropolisCraftBases`, including four variants each of Perandus, Veruso, Phrecia, Nevalius and Grattus matching the unique bases 0–4 rather than Helmet through Shield. The remaining 11 match rings, belt, talisman and armour bases. Leave the plural declaration alone.
- `AtlasThreadTiers`: bytes 85–92 are zero on all 100 rows; the long is an opaque placeholder, not a proven type. `AtlasThreadTypes` at 136 and `MapDevices` at 110 have two-word reference shapes (number + zero or paired null). Leave both unbound.
- `CustomAddModCurrency`: at 86 an integer (81/82), at 90 count/offset pairs (0/56, 1/72, 1/104) into 16-byte records, then two binary flags. No inferred target. `EndgamePlayerHideoutRewards` and `HideoutDoodads` end with an extra binary byte (15/325 and 1/1823 true). Constant bytes cannot disambiguate all possible field boundaries.

Exact-stride tests and the pinned layout digest guard the corrections. All 968 available tables open (+2,343 rows); 1,751,472 direct values checked with zero bounds failures or malformed reads, including the 228 previously blocked values. The unextended PoE 2 TSV remained byte-identical.
