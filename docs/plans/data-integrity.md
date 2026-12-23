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

- `uncatalogued`: DAT path from the bundle directory outside the candidate set, byte size, candidate rows and stride. -1 size means unreadable; -1 rows/stride means no plausible first marker; 0/0 is an empty header. Counts paths, not distinct tables. Not a recursive inventory of loose, localized, hidden or hash-only files. Some files use other formats.
- `table`: name, status (`ok`, `missing`, `unreadable`, `bad_layout`), selected path, rows (-1 if unavailable). Missing means no candidate found, not necessarily a missing bundle or an error in the game.
- `column`: table, name, encoding, link status, target, non-null values, nulls, distinct non-null values, empty lists, malformed reads, checked references, unmatched references, first unmatched row, element, integer value (-1 for text), target row count. Appended: target key name, offset, maximum frequency of one value, integer min/max, zero count, minus-one count, empty string count, count of 32-bit integers whose bits encode normal float32 values. Integer statistics exclude floats and strings; ignore zero placeholders for inapplicable or empty ranges. Distinct = 1 means constant among non-nulls. Locations are zero-based, scalar element 0; -1 denotes absent location/bound. The invalid count disambiguates a raw -1 value. Lists count individual elements. Distinct keys use validated UTF-16 content, the first reference word or the scalar bytes (floats are bitwise). Null markers follow the existing reader. A broken list counts one malformed read, not an invented number of elements.
- `row` and `offset` check the raw integer minus the declared origin against row bounds. `named` looks up exact text or integer keys, including empty strings. Named targets are reopened on demand; missing, malformed or non-unique target indexes are `unavailable`, not a set of invalid links. `unbound` means reference encoding without a target. `none` has no link. In-range does not establish semantic correctness.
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

## Phase 1 resumed: PoE 1 schema evidence (3.30.0.9.2)

Independent extraction and inspection of all rows supported these **PoE 1 only** deviations from dat-schema v7 (createdAt 1798027214). Recheck them when importing another schema. No older PoE 1 client was available to date the changes.

- `AtlasInfluenceData.Keys1`: the only populated list starts at payload offset 904, count 1; row 17's monster pack list starts at 908. The first four bytes are 15. A 16-byte foreign row consumes the next list. Retain the integer without assuming an index or a target.
- `NecropolisCraftingMods.CraftingItemType`: all 31 non-null values correspond to `NecropolisCraftBases`, including four variants each of Perandus, Veruso, Phrecia, Nevalius and Grattus matching the unique bases 0–4 rather than Helmet through Shield. The remaining 11 match rings, belt, talisman and armour bases. Leave the plural declaration alone.
- `AtlasThreadTiers`: bytes 85–92 are zero on all 100 rows; the long is an opaque placeholder, not a proven type. `AtlasThreadTypes` at 136 and `MapDevices` at 110 have two-word reference shapes (number + zero or paired null). Leave both unbound.
- `CustomAddModCurrency`: at 86 an integer (81/82), at 90 count/offset pairs (0/56, 1/72, 1/104) into 16-byte records, then two binary flags. No inferred target. `EndgamePlayerHideoutRewards` and `HideoutDoodads` end with an extra binary byte (15/325 and 1/1823 true). Constant bytes cannot disambiguate all possible field boundaries.

Exact-stride tests and the pinned layout digest guard the corrections. All 968 available tables open (+2,343 rows); 1,751,472 direct values checked with zero bounds failures or malformed reads, including the 228 previously blocked values. The unextended PoE 2 TSV remained byte-identical.

## Phase 1 follow-up scans (same builds)

| Metric | PoE 1 | PoE 2 |
|---|---:|---:|
| Opened / missing / bad layout / unreadable | 968 / 31 / 0 / 0 | 1,096 / 302 / 0 / 0 |
| Rows / physical columns | 578,289 / 7,694 | 544,273 / 8,811 |
| Direct checked / invalid | 1,751,472 / 0 | 1,122,761 / 0 |
| Named columns / checked / unmatched | 7 / 8,900 / 1,699 | 4 / 1,240 / 4 |
| Unavailable columns / populated values | 0 / 0 | 10 / 0 |
| Unbound columns / populated values | 133 / 7,461 | 239 / 16,792 |
| Unknown: constant / no values / varying | 379 / 3 / 1,346 | 454 / 170 / 1,530 |
| Elapsed / peak RSS (KiB), corrected schemas before extension | 2.26 s / 172,680 | 2.18 s / 269,236 |
| Elapsed / peak RSS (KiB), extended profiler | 2.20 s / 180,276 | 2.11 s / 285,140 |

Single local runs with the same measurement wrapper; not evidence of a speedup. All previously reported direct fields matched after the extension. Zero malformed reads. No live offset declarations; signed origins are fixture-tested. Only 5 and 9 Unknown-prefixed `int` columns respectively had even one normal float bit pattern; not sufficient to change a type.

**Coverage.** Joining `table` records by name across the reports: 10 PoE 1 and 266 PoE 2 missing names open in the other game, 21 shared names are absent in both (42 candidates), and 15 missing PoE 2 names have no PoE 1 declaration. This accounts for all 333, not why the client omitted them. Of 26 extra paths, 18 are empty; `mat_table.dat` and `languages.dat` in each game do not show standard row framing. Four PoE 1 candidates have data (rows × apparent stride): `LeaderboardMapDeviceLabel` 12×88, `LeaderboardMapDevice` 3×100, `GraphicalItemReceptacleSlot` 4×96, `BetrayalJobMonsterVarieties` 4×32. Keep them outside the graph pending field verification.

**Named-key exceptions.** Keep these as unresolved observations, not edges. Python on independently extracted PoE 1 bytes confirmed all 1,664 `WorldAreas.FirstEntry_NPCsKey` misses are empty strings, not null pointers. `ComponentAttributeRequirements.BaseItemTypesKey` has 15 nonblank misses (11 test effect paths and four weapon paths ending in 0). Both `Achievements.SetId` and `AchievementSetRewards.SetId` miss 10 times each against `AchievementSetsDisplay.Id` (51, 65, 70, 73, 74, 77, 78); PoE 2 misses twice per column starting with 4. Do not silently substitute row numbers. Before including these relationships in phase 2, review optional-key semantics and historical data. No graph or exporter behavior is inferred from frequency alone.

## Phase 2: checked reference graph

Use the same native profiler and setup above. No extra argument means no graph and the original TSV. Each graph command builds a fresh in-memory index and appends records before `end`. Keep the complete report for provenance; use filters only for display. Check exit status (including with pipelines) and `end` before consuming a report.

```bash
set -o pipefail
out=.cache/goose/integrity
client=.cache/pypoe/3.30.0.9.2
"$out/profile" 1 3.30.0.9.2 "$client" graph > "$out/graph.tsv"
"$out/profile" 1 3.30.0.9.2 "$client" references BaseItemTypes.dat 0 | awk -F '\t' '$1=="reference"'
"$out/profile" 1 3.30.0.9.2 "$client" impact BaseItemTypes.dat 0 3 | awk -F '\t' '$1=="impact"'
"$out/profile" 1 3.30.0.9.2 "$client" edges > "$out/edges.tsv"
tools/goose-test verify goose/tests/graph.goose
```

**Contract.** Nodes are all opened rows. Edges are matched declared `row`, `offset` or `named` occurrences, not assertions of semantic correctness. A target key must yield a unique index. Missing keys, invalid indices, unavailable targets, unbound columns, nulls and malformed reads create no edges; the original column findings remain in the report. No inferred relationships. There is no separate per-edge confidence score or corroboration flag. The build, layout digest, table path and physical column records identify each declaration and its check. IDs are deterministic for the same catalog and inputs only; never join numeric IDs across snapshots.

- `graph`: nodes, matched occurrences, logical array bytes, scan/build ns, verification ns. `graph` mode adds `lookup`: direction, rows queried, sum of opposite node IDs plus one per occurrence, elapsed ns. This measures a full in-memory sweep, not command startup or random-access latency.
- `query`: mode, seed table (exact name), zero-based row, optional maximum hops. `reference`: direction relative to seed, source table, row, column name, element, target table, row. Scalars have element 0. Both directions use newest occurrence first. Duplicates are retained; a self-reference appears in both directions.
- `impact`: shortest reverse distance, table, row. Breadth-first traversal reports each reachable dependent once up to the requested hop limit, excluding the seed even in cycles. This is potential data dependency, not proof a wiki page changes.
- `edges` mode emits `relation`: ID, source table ID, physical column ordinal, target table ID; `edge`: global source node, global destination node, relation ID, element. Table IDs follow `table` record order, column ordinals follow `column` order within that table. Add the row to the sum of preceding nonnegative table counts for a global node. All indices start at zero.

Two 32-bit heads per node and a single 24-byte record per occurrence (source, destination, relation, element, next outgoing, next incoming) avoid a second copy of the payload. Storage totals include the 12-byte relation records and 4-byte table bases, not spare capacity, catalog or reader scratch. Each chain must descend strictly in edge ID and have the correct node and table owner. Counts must cover every edge once in each direction and equal checked minus invalid. A failed invariant aborts instead of returning query results.

### Local measurements, same builds as phase 1

| Metric | PoE 1 | PoE 2 |
|---|---:|---:|
| Nodes / matched occurrences | 578,289 / 1,758,673 | 544,273 / 1,123,997 |
| Logical index bytes | 46,864,380 | 31,365,644 |
| Scan + build / verify | 2.242 s / 29.3 ms | 2.251 s / 18.2 ms |
| Outgoing / incoming sweep | 5.28 / 16.01 ms | 3.66 / 10.31 ms |
| Whole graph command / peak RSS (KiB) | 2.30 s / 222,744 | 2.29 s / 311,048 |
| Plain profiler before change / peak RSS (KiB) | 2.47 s / 180,112 | 2.22 s / 281,316 |
| Plain profiler after change / peak RSS (KiB) | 2.27 s / 180,784 | 2.08 s / 285,472 |

Single warm local runs with `measure.c`; small differences are noise. Plain reports matched byte for byte. Directory scratch is scoped before graph construction. As an independent query check, Python replayed `edges` into outgoing and incoming lists sharing `(src,dst,relation,element)` tuples. Summing `e[1]+1` over every outgoing list and `e[0]+1` over every incoming list matched both native digests (124/254 ms and 80/157 ms respectively). This compares traversals only, not Python DAT loading. Replaying newest first also reproduced all 160/13 reference records and 19/11 three-hop dependents for `BaseItemTypes.dat` row 0. Replay checks indexing and traversal, not the original schema interpretation. The native tests add cases, not migrated Python coverage; inventory is unchanged.

## Phase 3.1: blind relationship recovery

Run `recover` instead of `graph` with the same executable. This is a benchmark, not a schema generator. The unit of evaluation is one physical direct-reference column with an available declared target, not one row. Named and offset links, unbound fields and unavailable targets are outside this experiment. Keep self references separate: the one-word encoding already identifies the source table. No graph or schema is modified.

```bash
out=.cache/goose/integrity
"$out/profile" 1 3.30.0.9.2 .cache/pypoe/3.30.0.9.2 recover > "$out/recover1.tsv"
"$out/profile" 2 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 recover > "$out/recover2.tsv"
grep '^recovery_summary' "$out"/recover{1,2}.tsv
tools/goose-test verify goose/tests/recovery.goose
```

**Holdout.** For each source table, omit **all** its outgoing declarations from the training counts. The predictor uses physical reference width, raw integer range and distinct count, table sizes and other sources' populated direct declarations. No column names, destination IDs for the held source, checked/invalid counts or resolved edges enter prediction. This tests single-build agreement with existing declarations, not semantic truth or generalization to unknown columns. The TSV includes declarations for auditing **after** prediction; it is not itself a blinded training set.

For external links discard self and sizes that cannot hold every raw index. The baseline picks the unique smallest fit. Rank candidates by `(1 + incoming columns) × reciprocal × ((max + 1) / rows)^min(distinct, 8)`, with reciprocal 4 if the candidate references the held table, 1 otherwise. These are heuristics, not probabilities. Abstain unless exactly one candidate fits or at least four distinct values give a winner with at least four times the runner-up score. Count ties spanning a rank cutoff as misses, irrespective of display order. Empty or malformed columns are skipped, not abstentions.

`recovery`: table, column, declared target, decision (`match`, `miss`, `abstain`, `empty`, `malformed`), compatible count, top-one hit, top-five hit, five candidate names (`-` pads missing ranks). `recovery_summary`: type and counts. Top-k includes abstentions; `wrong` counts only accepted disagreements. Always require successful exit and `end`.

| External links, same builds | PoE 1 | PoE 2 |
|---|---:|---:|
| Tested / skipped | 2,027 / 76 | 1,989 / 438 |
| Median compatible tables | 42 | 49 |
| Smallest-fit baseline | 476 (23.5%) | 408 (20.5%) |
| Top one | 664 (32.8%) | 733 (36.9%) |
| Top five | 1,242 (61.3%) | 1,225 (61.6%) |
| Accepted / disagreements / abstained | 473 / 181 / 1,554 | 520 / 120 / 1,469 |
| Agreement among accepted | 61.7% | 76.9% |
| Top five with ≥32 distinct IDs | 70.8% (657 columns) | 77.7% (547 columns) |

All 47 and 53 populated self references matched by encoding; 3 and 11 were empty. An independent Python replay from plain TSV reproduced candidate order and decision counts. Profiling-only reports were byte-identical and graph counts and lookup checksums unchanged. New fixtures are additional research coverage, not Python ports.

**Decision:** 301 of 993 accepted external guesses disagree with declarations. Even a wide score margin is insufficient to promote a relationship. Keep unknowns unbound. Before applying the ranker to unknowns, test additional independent evidence, especially row movement across historical builds using stable identifiers, on held-out data. Do not tune and report accuracy on the same labels.

Native `measure.c` time / peak KiB (PoE 1, PoE 2): previous plain scan 2.28 s / 180,888 and 2.09 s / 285,444; final plain scan 2.93 s / 179,796 and 2.58 s / 283,852; final recovery 2.61 s / 179,644 and 2.51 s / 283,440. Single runs include I/O and variable host load; do not infer a speedup. Recovery needs column summaries rather than an occurrence graph.
