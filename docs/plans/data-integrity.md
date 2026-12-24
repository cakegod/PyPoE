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

## Phase 3.2: historical movement (PoE 2, 2026-12-23)

Use the phase 1 build command. Pass the **newer** patch and root first, then `history OLD_PATCH OLD_ROOT`. Use immutable roots. Both client build checks run; comparison is within one game only.

```bash
out=.cache/goose/integrity
"$out/profile" 2 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 history 0.5.5.10 .cache/pypoe2/0.5.5.10 > "$out/history.tsv"
awk -F '\t' '$1=="movement_summary" || $1=="recovery_summary" || ($1=="movement" && $9=="true" && $6!=$10)' "$out/history.tsv"
tools/goose-test verify goose/tests/history.goose
```

**Join.** Compare current catalog names against the earlier catalog, using each build's physical layout and normal candidate precedence. Both sides must declare a unique scalar non-foreign `Id` of the same text/integer encoding. Require distinct, complete, nonblank IDs in both snapshots. Join exact values, not ordinal positions. A key change looks like removal plus addition; uniqueness does not prove semantic stability. Compare the same physical reference name and encoding on matched source rows. Names locate corresponding fields only, never candidate targets. Ignore nulls and unreadable values, and skip unequal-length lists; equal-length lists use the same element position, so reordering or content edits can confound the comparison.

**Frozen movement rule (`f925b14f`).** For each populated external direct column, count distinct changed `(old index, new index)` pairs, not occurrences. For every other aligned table large enough for the current range, count how often its independently joined IDs moved exactly as observed. Missing candidate IDs contribute no matches. Accept the leader only with ≥3 matching pairs, ≥80% of changes explained and ≥2 more matches than the runner-up. Unchanged positions never vote. The historical scorer receives neither the held target nor its prior declaration. `combined` promotes the accepted movement leader to rank one, retaining the remaining order, or falls back to phase 3.1 unchanged. This is a research comparison, not a graph or schema update.

**Additional TSV records** (keep the original `build`, `column`, `recovery` and `end` records):

- `previous`: game, earlier build, layout digest. `overlap`: current table, status (`current_unavailable`, `not_catalogued`, `missing`, `unreadable`, `bad_layout`, `no_unique_id`, `invalid_id`, `aligned`). It is not a census of old-only tables.
- `identity`: table, old rows, current rows, IDs added, removed, moved among retained IDs. Only aligned tables contribute.
- `movement`: source table, column, unchanged occurrences, distinct changed pairs, leading candidate or `-`, support, runner-up support, accepted flag, current declaration for evaluation. An unaccepted leader is not a prediction. `movement_summary`: changed columns, accepted, correct against declarations. `recovery_summary combined` uses the full external denominator, including fallback.

### Measurements

Local inventories: `0.5.5.10` opened 1,010/1,312 tables (296 missing, 6 bad layouts); `1.0.0.4.3`, `1.0.0.5.2` and `1.0.0.5.3` each opened 1,096/1,398. Only one PoE 1 build was available. Development used the first two transitions; the rule was committed before comparing historical movement into `1.0.0.5.3`. This is a new transition, **not** an independent set of labels: the newest build was already profiled in phase 3.1, the long comparisons share a starting build, and the final two snapshots have no observed movement on the aligned cohort. Do not pool these as independent trials.

| Earlier → newer | Aligned tables | Added / removed / moved IDs | Changed columns | Movement matches / accepted | Combined top one / tested | Native time / peak KiB |
|---|---:|---:|---:|---:|---:|---:|
| 0.5.5.10 → 1.0.0.4.3 | 308 | 35,539 / 3,787 / 170,066 | 474 | 304 / 307 | 868 / 1,987 | 3.15 s / 340,460 |
| 1.0.0.4.3 → 1.0.0.5.2 | 355 | 213 / 76 / 55,949 | 98 | 56 / 57 | 755 / 1,989 | 3.28 s / 343,628 |
| 1.0.0.5.2 → 1.0.0.5.3 | 355 | 0 / 0 / 0 | 0 | 0 / 0 | 733 / 1,989 | 5.14 s / 343,360 |
| 0.5.5.10 → 1.0.0.5.3 | 308 | 35,719 / 3,830 / 170,029 | 475 | 305 / 308 | 870 / 1,989 | 3.60 s / 337,628 |

`measure.c` single runs, including TSV output; prior single-build `recover` on `1.0.0.5.3` took 2.31 s / 284,548 KiB. Cache state varies. Removing the extra records reproduced all four corresponding newer-build baseline reports byte for byte. Independent summary checks verified ID balances, thresholds, overrides and accepted/error counts. Native tests add no migrated cases; inventory unchanged.

On the long final pair movement alone agreed **99.0% at 15.5% coverage** (308/1,989). Combined top one rose from 36.9% to 43.7%, top five from 61.6% to 64.6%, accepted agreement from 400/520 (76.9%) to 580/673 (86.2%). The 95% aspiration is **not** met by the combined method. `GrantedEffects.StatSet` tracked `GrantedEffectStatSets` for 7,847 of 7,851 changed pairs. Counterexamples: `AdvancedSkillsTutorial.SkillGemsKey` and `SkillGemInfo.SkillGemsKey` selected `GemEffects` instead of `SkillGems`; `EndgameMapBiomes.WorldArea` selected `GrantedEffects` instead of `WorldAreas`. On the middle transition `RitualRuneTypes.MonsterPacks` selected `MonsterTypes` instead of `MonsterPacks`. All declared alternatives lacked a usable declared unique `Id`. Keep these as disagreements, not schema fixes. Next test additional independent keys and new patch transitions before trusting unknown-target suggestions.

## Phase 3.3: alternative identity experiment

Use `identify OLD_PATCH OLD_ROOT` instead of `history OLD_PATCH OLD_ROOT` with the phase 1 executable. `history` retains its original rules. `identify` first constructs declared `Id` anchors, then compares alternative fields by exact name and physical encoding. Require complete, nonblank, distinct values in each build and at least three matches covering ≥80% of the smaller table. Exclude ambiguous joins where qualifying keys disagree. These are experimental correspondences, **not** permanent identities.

- For tables without a declared unique `Id`, test empirically unique text `Id`, other declared unique scalar keys, and declared unique direct foreign keys. For a foreign key, translate old rows through a different table's declared `Id` mapping; never compare raw foreign ordinals. No chains or self-bootstrap. Foreign-derived mappings are `target_only`: they cannot supply source observations, since that would expose a held-out declaration. `alternate_id` reports table, selected field and strategy (`observed_id`, `unique`, `foreign`). `no_safe_key` means no admissible alternative or disagreement.
- For control tables, hide `Id` and compare independently constructed alternative mappings against the known correspondence. `blind_id` reports table, candidate field, method, retained, predicted, correct, moved and correctly recovered moved rows. Ordinary text and `Metadata/` paths are diagnostic only. On 0.5.5.10 → 1.0.0.5.3, 102 qualifying **field trials** on 56 of 308 control tables gave 3,494/3,495 correct predicted correspondences and recovered 1,353/1,384 moved rows. One error was `EndgameMapContent.Name`. The trials overlap; they are not independent rows or a measure of whole-catalog coverage. All qualifying blind controls here were text or paths. There were no qualifying foreign controls, and an empirical `Id` cannot be validated by matching itself. Do not extrapolate these rates to the added joins. Composite and structural fingerprints remain untested.

| PoE 2 comparison | Tables aligned incl. target-only | Movement matches / accepted | Combined top one / tested |
|---|---:|---:|---:|
| 0.5.5.10 → 1.0.0.4.3 | 563 | 428 / 429 | 931 / 1,987 |
| 1.0.0.4.3 → 1.0.0.5.2 | 617 | 77 / 77 | 758 / 1,989 |
| 1.0.0.5.2 → 1.0.0.5.3 | 617 | 0 / 0 | 733 / 1,989 |
| 0.5.5.10 → 1.0.0.5.3 | 563 | 427 / 428 | 930 / 1,989 |

On the long final comparison: 308 original anchors + 172 empirical IDs + 21 other unique keys + 62 foreign joins. Movement agreement 99.77% at 21.52% coverage. Combined accepted agreement 668/746 (89.54%); top five 1,313/1,989. `SkillGemInfo.SkillGemsKey` now selects `SkillGems` via `BaseItemTypes` (24 vs 21); `AdvancedSkillsTutorial.SkillGemsKey` ties 3–3 and `EndgameMapBiomes.WorldArea` leads only 5–4, both abstentions. `RitualRuneTypes.MonsterPacks` ties 13–13 on the middle transition. A **new disagreement** remains: `EnvironmentTransitions.Environment` selects `MiscObjects` on three pairs instead of `Environments`. These are reused transitions, not fresh validation data. No automatic changes.

## Phase 3.4: review-only suggestions

```bash
out=.cache/goose/integrity
"$out/profile" 1 3.30.0.9.2 .cache/pypoe/3.30.0.9.2 suggest > "$out/suggest1.tsv"
"$out/profile" 2 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 suggest 1.0.0.4.3 .cache/pypoe2/1.0.0.4.3 > "$out/suggest2.tsv"
awk -F '\t' '$1=="suggestion" && ($4=="movement" || $4=="no_fit")' "$out/suggest2.tsv"
tools/goose-test verify goose/tests/identity.goose
```

`suggestion` covers each unbound physical column: table, field, decision, compatible count, unchanged occurrences (-1 if unavailable), distinct changed pairs, movement leader, support, runner-up support, five single-build candidates. Only `movement` passes the historical threshold. `abstain`, `no_fit`, `empty` and `malformed` propose no target. A printed leader or shortlist alone is not a recommendation. Unknowns never train the ranker or affect its metrics. No edges, schema or wiki data are written.

PoE 1: 133 columns, 7,461 populated values; 80 empty, 53 abstentions. PoE 2: 239 columns, 16,792 populated values; 121 empty, 114 abstentions, one `no_fit`, three movement suggestions on 1.0.0.4.3 → 1.0.0.5.3. All three suggest `Mods.dat` with zero runner-up matches:

| Source | Explained distinct movements |
|---|---:|
| `Expedition2Runes.Key1` | 26 / 26 |
| `MonsterVarieties.Keys3` | 27 / 27 |
| `UniqueSoulEntrapment.Keys1` | 276 / 276 |

The oldest snapshot lacks the first two fields and the third table. It cannot corroborate these suggestions. `CraftingBenchOptions.Keys1` has 85 occurrences of 25,769,803,777, outside every target. Inspect the raw element layout before interpreting it as a reference.

Native `measure.c` time / peak KiB, single runs: remeasured long-gap `history` 3.18 s / 341,028; `identify` 4.16 s / 343,620; `suggest` 4.24 s / 343,972. The shorter 1.0.0.4.3 comparison with suggestions took 4.47 s / 348,308. Original long-gap `history` remained byte-identical. Removing suggestion records reproduced the respective PoE 1 `recover` and long-gap PoE 2 `identify` reports byte for byte. New tests are research fixtures; migration inventory unchanged.

## Phase 3.5: reviewed corrections

Rebuild the phase 1 executable after changing the bundled catalog. The phase 3.4 numbers above describe the **old** schema. Kept field names for compatibility: destinations are much clearer than the gameplay roles of the fields. Python and the embedded Goose catalog now agree on these changes. No change to inference thresholds or automatic promotion.

### PoE 2 crafting: a list crossed a payload boundary

Read `CraftingBenchOptions.datc64` independently via the upstream filesystem. In each of the four builds all 85 records (206 bytes each) share **one** `Keys1` payload, not 85 independent observations. At record offset 76 the two little-endian 64-bit words are count 1 and offset 128 (0.5.5.10) or 142 (1.0.0.x), relative to the variable data marker. The first `CraftingCategory` list starts exactly four bytes later, at 132 or 146. The bytes are `01 00 00 00 | 06 00 00 00 ...`. Reading a foreign row consumed the next list's first four bytes. `ref|list|int` gives `[1]` and preserves `[6,7,8,5,4,9,10,11]` for the first category list. Width is supported; signedness and meaning are not established. Recheck if the length or values change.

### Both games: a range-valid but incorrect target

`EnvironmentTransitions.Environment` points to `MiscObjects`, not `Environments`. Linear transitions have `env_line_start` and `env_line_end`; radial transitions have `env_radial_point`. The corresponding objects are `EnvLineStart`, `EnvLineEnd`, `EnvRadiusNode` in that order. Their ordinals are 102–104 in PoE 1 3.30.0.9.2, 62–64 in PoE 2 0.5.5.10 and 77–79 in all three newer snapshots. The old target gives unrelated names (including `Desert_1`, `AtlasExiles4_BossFight` and `3_14_2`). Six occurrences per build but only three distinct pairs. Empty lists supply no evidence. This was the only distinct accepted movement contradiction across the four phase 3.3 comparisons, repeated on two overlapping intervals.

### PoE 2 modifiers

For each source ID and list position resolve the proposed ordinal into `Mods` and check its ID, domain, generation type, all eight stat links and `Tags`. On 1.0.0.4.3, 1.0.0.5.2 and 1.0.0.5.3 the ordered source/target IDs, stat IDs and tags agree across all 331 occurrences per build. All `Tags` lists were empty. The matches supplement the movement evidence above, not three independent historical transitions.

| Field now targeting Mods | Evidence and limits |
|---|---|
| `Expedition2Runes.Key1` | 26 monster mods (25 unique, one prefix). 25 rune-specific IDs, e.g. Fire → `PlayerExpeditionMonsterModRuneFire` with fire gain. Rage → `PlayerMonsterPeriodicEnrage1` is the naming exception. |
| `MonsterVarieties.Keys3` | 29 monster mods (26 prefix, three suffix), 27 distinct, all `Monster…`. Cold and lightning Grimdrop variants link to chilled and shocked ground trails respectively. Only ten occurrences have direct stats. |
| `UniqueSoulEntrapment.Keys1` | 276 distinct unique item mods, all `UniqueDomhan…`, all with stats. E.g. Sevira → `UniqueDomhanSevira4` with corrupted blood on hit. Not every suffix matches the source ID (Steel → `UniqueDomhanDuelist1`). |

Regression: `tools/goose-test verify goose/tests/schemas.goose` checks both games' targets and reproduces the original 25,769,803,777 overread with adjacent synthetic lists. `bash tools/ci/goose-schema.sh` checks Python/catalog parity. These are new integrity regressions, not additional migrated tests. For future audits run `suggest` per snapshot pair and filter accepted contradictions separately from unbound suggestions:

```bash
awk -F '\t' '($1=="movement" && $9=="true" && $6!=$10) || ($1=="suggestion" && ($4=="movement" || $4=="no_fit" || $4=="malformed"))' "$out/suggest2.tsv"
```

After correction only the five expected PoE 2 `column` records changed out of 8,811. 331 additional checks, no new invalid references (four unrelated `SetId` failures remain). 235 unbound columns: 121 empty, 114 abstentions. Long comparison movement agreement 428/428; 1.0.0.4.3 → 1.0.0.5.3 agreement 80/80. This is **in-sample** after updating declarations, not a fresh accuracy measurement. Warm `measure.c` repeats of the latter `suggest` comparison: old 4.19 s / 348,616 KiB, new 4.43 s / 350,028 KiB. Each version reproduced its own first report byte-for-byte; first times varied widely (30.42 and 5.30 s). No speed claim.

## Phase 3.6: variable payload coverage and the 1.0.1.1 holdout

After rebuilding the phase 1 binary, use `payload` for an offline review. The examples below use the separate HDD cache used in this experiment, not a change to the pinned client.

```bash
new=.cache/goose/bounds/client/1.0.1.1
"$out/profile" 2 1.0.1.1 "$new" payload > "$out/layout.tsv"
"$out/profile" 2 1.0.1.1 "$new" suggest 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 > "$out/fresh.tsv"
awk -F '\t' '$1=="collision" || ($1=="payload" && $7) || ($1=="table" && $3=="bad_layout")' "$out/layout.tsv"
tools/goose-test verify goose/tests/profiling.goose
tools/goose-test verify goose/tests/schemas.goose
```

- `payload` adds one row per readable table: table, variable bytes excluding marker, nonempty span occurrences, exact duplicates, collisions and unclaimed bytes. Offsets are **relative to the marker**, starting at 8. List storage, pointed integers and double-terminated UTF-16 (including strings inside lists) are recorded during validated reads. Empty lists and malformed reads claim no range of their own. Use `column` counts to distinguish absence from decoding failures.
- `collision` and `gap`: table, then two sets of field, row, element (`-1` for the whole field), inclusive start and exclusive end. `-` denotes a table boundary. Sort per table; compare each distinct range to the preceding range reaching furthest right. This produces a witness, not every pair. Exact aliases are not errors and do not prove types agree. Partial overlaps can be intentional, and gaps can be padding, unreferenced data or short reads. Neither is grounds for automatic correction. Tables with unsupported strides are excluded, not validated.
- Synthetic regressions include the original crafting overread, shared strings, empty lists, malformed pointers, leading/trailing gaps and nested ranges. These new fixtures do not port additional Python cases.

### New client, frozen pre-review catalog

The live version lookup returned 1.0.1.1. Against 1.0.0.5.3, before updating any declarations for this patch (catalog digest `ccdde1bc…`), 458 of 1,973 tested columns showed movement. **303/303 accepted** agreed with declarations (15.36% coverage). Combined ranking: 821 top-one, 1,246 top-five, 103 disagreements among 650 accepted. These rates are not interchangeable. The three recently bound `Mods` fields independently tracked all 26, 27 and 276 distinct moves with zero runner-up support. The six environment occurrences did not move. This is a new transition with a reused starting snapshot, not an independent sample of every schema field.

Two newly suggested targets had zero runner-up matches. Upstream filesystem extraction plus ID resolution on both snapshots confirmed:

| Source | Movement | Additional evidence |
|---|---:|---|
| `ConquerorsRangedEffects.Key0` → `MiscObjects` | 16/16 | Every source and target ID matches exactly, including the new 17th identity `ConquerorsVampireClericBloodBlast`. |
| `GrantedEffectStatSetsBooleanTemplates.Keys0` → `Stats` | 11/11 | 14 occurrences in ten templates. All retained lists preserve ordered stat IDs. New `CannotBeDodgedEvadedOrBlocked` resolves to `base_skill_cannot_be_avoided_by_dodge_roll_or_evaded_or_blocked`. |

### Raw layout findings

Two PoE 2 byte lists left precisely 15 unclaimed bytes per element. Verified against independently extracted files on all five snapshots. Preserve the field names, use `ref|list|ref|out` and leave targets unbound:

- `EndgameMapContentAddition.Data0` at row offset 40: empty in 0.5.5.10. On all four modern snapshots 17 lists of eight `(ordinal, 0)` pairs, ordinal sequence `0,1,2,3,4,5,10,11`. Previously eight zero bytes per list. Recovered 2,040 bytes.
- `MonsterVarieties.Data1` at offset 835: 31 pairs in 0.5.5.10, 43 in each modern build. Ordinals 4, 40, 45, 47, 54 on 1.0.1.1, second words all zero. Recovered 645 bytes. Small ordinals made the old byte values look correct.

The 1.0.1.1 snapshot is **not fully supported**. Compared raw record strides with 1.0.0.5.3: `GraphicalItemExchange` 76→92, `PassiveJewelArt` 48→56, `RogueExiles` 256→272, `ConquerorsTroopVeterancy` 16→24, `DuplicantType` 111→110, `EndgameQuickActionButtons` 81→90. Two newly visible uncatalogued files: `AzmeriArtVariations` (2 × 72), `RogueExileVisualArmourOverride` (85 × 36). Don't assume changes are tail additions or silently advance the default patch.

### Final payload measurements

| Build | Readable tables | Span occurrences | Exact aliases | Collisions | Unclaimed bytes |
|---|---:|---:|---:|---:|---:|
| PoE 1 3.30.0.9.2 | 968 | 2,629,040 | 1,306,630 | 1 | 11,654 |
| PoE 2 1.0.0.5.3 | 1,096 | 2,730,252 | 1,560,539 | 2 | 1,625 |
| PoE 2 1.0.1.1 | 1,090 | 2,737,091 | 1,564,190 | 2 | 1,607 |

PoE 1 `DelveFeatures` at 1044 and PoE 2 `GeometryAttack` at 2220 and 5548 have equal starts but different ends. Review sharing before concluding overread. Post-review 1.0.1.1 checks increased by 31 to 1,129,425 without changing the four invalid references. Movement agreement 305/305 now includes two in-sample corrections; 113 unbound fields abstained, 108 were empty.

Single native runs (seconds / peak KiB, `measure.c`), original ordinary → final ordinary → final warm payload: PoE 1 2.40 / 179,772 → 2.37 / 179,856 → 2.59 / 215,544; PoE 2 1.0.0.5.3 2.21 / 284,268 → 2.69 / 284,648 → 3.11 / 309,936. Timing is cache-sensitive (first final PoE 2 payload run 12.51 s). Both repeat audits were byte-identical. Removing the three extra record types reproduced ordinary output exactly, compared within the same schema revision. New 1.0.1.1 payload 8.69 s / 314,356 KiB, historical suggestions 4.67 s / 355,048 KiB.

## Phase 3.7: blind contiguous layout comparison and 1.0.1.1 support

Rebuild `dat_profile` as above. `evolve` probes the **old** catalog against the newer files even when a reviewed schema is available. `build` identifies the requested build, `baseline` the catalog used. `uncatalogued` is relative to that baseline. Run ordinary `payload` and `suggest` separately for post-review checks.

```bash
"$out/profile" 2 1.0.1.1 "$new" evolve 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 > "$out/evolve.tsv"
"$out/profile" 2 1.0.0.5.2 .cache/pypoe2/1.0.0.5.2 evolve 1.0.0.4.3 .cache/pypoe2/1.0.0.4.3 > "$out/control.tsv"
awk -F '\t' '$1=="candidate" || $1=="stride" || $1=="unpaired"' "$out/evolve.tsv"
```

`stride` reports table, old width, tentative new width, rows and number of surviving hypotheses. `unpaired` means the old path couldn't be read. `candidate` gives table, zero-based old byte offset, edit kind, matched IDs, equal scalar observations and compared scalar observations (including the ID itself). Enumerate whole-column removals or a small menu of insertions at column boundaries. Check the marker, payload reads, boolean range and foreign second-word convention on every row. Compare scalar bytes and decoded strings only on complete unique `Id` joins, never raw foreign ordinals or pointer bytes. Zero matches is not a positional fallback. Report alternatives, not automatic changes. Missing tables, same-width substitutions, arbitrary combinations of edits and markers obscured by earlier marker-like bytes are not solved. Candidate list widths are hypotheses, not element-type guarantees.

Control: 1.0.0.4.3 → 1.0.0.5.2 recovered `MapPins` 226→258 at byte 226, one candidate, 803 aligned rows, 10,439/10,439 compared observations preserved. The real 1.0.1.1 comparison found six stride changes. All reviewed positions were present, but only three had a single candidate. This is a retrospective check of a limited edit menu, not an accuracy estimate on unseen patches.

| Table | Candidates | Reviewed change and evidence |
|---|---:|---|
| GraphicalItemExchange | 1 | At 76, `Confirmation` → `ClientStrings2`. Six nulls, `UniqueExchange6` points to `UniqueExchange6Confirm` (1449). |
| PassiveJewelArt | 1 | At 48, `FilledSocketImage` strings: diamond, red, green and blue art paths. |
| RogueExiles | 7 | At 256, `VampireName` → `Words`. Resolve via monster IDs and word text: 17 vampire names, existing `Name` still Abyss. The old Monk2 → AbyssMonk1 naming anomaly persists. Raw ordinal equality would favor the wrong column. |
| ConquerorsTroopVeterancy | 3 | At 16, description string, 6/6 preserved scalar observations; Veteran and Elite describe 50% and 100% more life and damage. |
| DuplicantType | 4 | Remove `Flag3` at 11 (24/24 compared observations preserved versus 21/24 for each alternative). Keep `Flag4` named as before. |
| EndgameQuickActionButtons | 1 | At 81, boolean and label, including `Fire Weapon` and `Destroy Castle`. |

New tables: `AzmeriArtVariations` has Default and Vampire IDs with four `MiscAnimated` references each (9356–9363: portal, burning aura, fog, final nova). `RogueExileVisualArmourOverride` has 85 distinct exile/slot pairs: five per exile, slots 6–10 and `ItemVisualIdentity` 7168–7172 with corresponding Bloodreaver pieces. The override references `RogueExiles`, not the reverse. All eight tables were independently extracted and read in Python and checked by the native profiler. Layout selection starts at **1.0.1.1**; the pinned download is unchanged.

The initial versioned update preserved the 1.0.0.5.3 payload report byte-for-byte. The audit then exposed a separate existing `DuplicantType.Data0` under-read: counts 1, 1, 2, 2 at offsets 56, 56, 172, 240 leave 15 bytes unclaimed. Signed 32-bit entries give `[-50]`, `[-50]`, `[-50,1]`, `[100,1]` on both builds. Corrected for all layouts containing the table. Both payload reports and the new historical report remained identical apart from digests and that field's coverage and values. All eight tables now have zero unclaimed bytes or collisions.

Final 1.0.1.1: 1,098 readable / 1,400 catalogued, 302 missing, zero width failures, 11 uncatalogued files. 545,873 records, 1,129,776 checked references, four existing `SetId` failures, no malformed values. 307/307 accepted movement predictions agreed (two additional `DuplicantType` stat links); post-review, not another holdout. Native `measure.c` seconds / peak KiB: 1.0.1.1 payload 2.69 / 314,496, suggest 4.06 / 355,320, evolve 1.21 / 276,244. Initial evolution scan 4.60 / 275,836; identical candidate and stride rows before and after the new schemas. Cache state varies; no speedup claimed.

## Phase 3.8: combined patch investigation

Use `evolve` separately for blind layout work. Once the current catalog is readable, `investigate` combines the current payload audit, checked graph and historical `suggest` evaluation. It shares the current column scan, not the historical reads. Both client roots must match their build labels.

```bash
"$out/profile" 2 1.0.1.1 "$new" investigate 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 > "$out/review.tsv"
awk -F '\t' '$1=="dependency" && ($2=="RogueExiles.dat" || $4=="RogueExiles.dat")' "$out/review.tsv"
```

`dependency` fields: source table, physical column name, target table, distinct source rows with a valid link, valid occurrences, then the first valid source row, element and target row in scan order (all three −1 if empty). Coordinates are zero-based, build-local; scalar element is 0. Counts are per relationship, not additive across columns. A repeated list reference counts once toward source rows and twice toward occurrences. Invalid references stay in `column`, not the graph. Unavailable targets have no dependency record. These are current dependencies, **not** evidence that every dependent row changed. Use `references` or `impact` to investigate individual rows.

1.0.0.5.3 → 1.0.1.1: 2,508 available relationships (451 without valid edges), 10 unavailable. Each occurrence count matched `checked − invalid` for its column, totaling 1,129,772. Two `SetId` failures each in `Achievements` and `AchievementSetRewards` remain excluded. All 85 override rows link to both an exile and a visual. `GraphicalItemExchange.Confirmation` has one valid link, row 5 → `ClientStrings2` row 1449.

Native `measure.c` runs: 4.65 s / 386,360 KiB and 4.54 s / 386,356 KiB peak RSS. Non-timing output repeated exactly. Selecting the standalone record types reproduced all 11,500 `payload` and 16,417 historical `suggest` lines byte-for-byte. The combined run needs more memory than either separate scan (phase 3.7); use individual modes for narrower questions. Native `test_review_dependencies` covers duplicate elements, empty relations and global node numbering across an empty table.

Downstream check: rebuild the native CLI, then run `bash tools/ci/goose-wiki.sh "$new"` with the absolute 1.0.1.1 root. The PoE 2 suite matched this checkout's Python output for ascendancies, tags, gem tags, gem inspection, full gem export and both check formats, OT, monster and minimap modules, modifier rows 0–20, bows and life/mana flasks. All 1,385 exported gem round trips passed (2,770 assertions). This tests output agreement, not independent validation of shared schema assumptions or every item and modifier.

## Phase 3.9: semantic patch diff and item review

Rebuild `dat_profile` as above. Use `diff` for changes to matched entities, `investigate` for payload and discovery evidence, and `evolve` for blind layout work.

```bash
"$out/profile" 2 1.0.1.1 "$new" diff 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 > "$out/diff.tsv"
awk -F '\t' '$1=="diff_summary" || $1=="review_item"' "$out/diff.tsv"
awk -F '\t' '$1=="opaque" {print $8, $9}' "$out/diff.tsv" | sort | uniq -c | sort -rn | head
```

Only complete, unique, declared scalar `Id` joins on both builds qualify. `overlap` reports coverage; an unmatched table is **not** unchanged. `schema` reports field name and old/new encoding for added, removed or retyped columns in paired catalog entries with readable current data, even without a row join. It does not infer a rename or detect a pure reorder. `not_catalogued` means absent from the old catalog, not proof of new content.

- `added`, `edited`, `removed`: table, local row (old for removals), JSON ID. `moved` in `diff_summary` counts retained IDs at different ordinals and can overlap edits. Only additions and named edits seed current graph traversal. Removed entities are reported but have no current node.
- `change`: table, column, old row, new row, target table or `-`, ID, old value, new value. The last three fields are JSON. Compare decoded strings, ordered list contents and stored numeric values (floats bitwise). Direct zero-offset relationships compare translated target IDs, **not** the displayed build-local ordinals. `links` counts changed cells, not list elements. Named-key, offset, unbound and unaligned links are `unresolved`; invalid comparisons are `uncertain`. No inferred joins.
- `opaque`: same fields as `change`, but numbered `Unknown`, `Flag` and `Data` placeholders do not seed impact on their own. They may be real changes; review separately. A dominant transition across unrelated tables is a schema investigation lead, not proof of a reference.
- `affected`: shortest reverse distance (1–2), dependent table and row, then one next table and row toward a seed. Follow the latter until `edited` or `added`. Multi-source traversal deduplicates cycles, repeated elements and shared dependencies. `review_item`: distance (0 for a seed), current `BaseItemTypes` row, JSON metadata ID and display name. Candidates are not canonical wiki titles or proof that rendered text changes. This is not a full article dependency model.

**PoE 2 1.0.0.5.3 → 1.0.1.1.** 355 aligned tables, 741 without a safe join, 302 unavailable, two outside the prior catalog. 718 IDs added, 83 removed, 112,361 moved and 491 edited (514 named value and 281 relationship changes). 268 unresolved columns. `Mods.SpellDamage1` changed from 9–14 to 14–18. `Runemastered Torment Jacket` became `Runemastered Reckoner Jacket` under the same ID. 23,174 of 23,314 opaque changes were 5029 → 5031. Seeding opaque changes too produced 5,861 item candidates; excluding them left 39: 36 additions, one rename and two indirect candidates (Artificer's Shard and Coalesced Essence, both via inventory sound effects). Across all tables 3,134 other rows were one hop away and 7,159 two hops away.

Native `measure.c`: 4.23 and 4.48 s, peak 365,400 and 365,392 KiB (initial unfiltered prototype 4.73 s / 365,456 KiB; different output, not a speed comparison). Repeated non-timing rows matched, as did existing `investigate` output. Reconciled added, removed and moved totals against historical `identity` rows restricted to the same 355 tables. Checked every emitted JSON field and predecessor distance. `goose/tests/history.goose` covers moved, replaced and invalid targets, string relocation, ordered lists and placeholders; `goose/tests/graph.goose` covers multiple overlapping seeds.

## Phase 3.10: trace an ordinal hypothesis across builds

```bash
"$out/profile" 2 1.0.1.1 "$new" trace 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 5029 5031 > "$out/trace.tsv"
awk -F '\t' '$1=="trace" || $1=="structural_control"' "$out/trace.tsv"
```

`trace` tests the hypothesis that two nonnegative zero-based numbers identify the same target row. It lists every readable current table large enough for the new ordinal: table, proposed old and new row, status and actual new row (−1 if unavailable). `match` is necessary, not sufficient. `different`, `outside` and `removed` contradict that continuity; `unresolved` lacks a usable map. Consult `overlap` and `alternate_id` for anchor provenance. The query checks both builds but skips the ordinary column audit. It does not infer a key, offset, missing-value convention or meaning from frequency.

The 23,174 identical transitions came from **12 columns in 10 strictly aligned tables**, not 23,174 independent confirmations. The dominant `PassiveSkills` values across five local builds were 4839, 5029, 5029, 5029 and 5031. Repeating the query on each adjacent build gave:

| Current build | Proposed shift | Match | Different | Unresolved | Native s / peak KiB |
|---|---|---:|---:|---:|---:|
| 1.0.0.4.3 (from 0.5.5.10) | 4839 → 5029 | 0 | 16 | 6 | 2.47 / 347,008 |
| 1.0.0.5.2 | 5029 → 5029 | 13 | 4 | 5 | 2.66 / 355,096 |
| 1.0.0.5.3 | 5029 → 5029 | 17 | 0 | 5 | 2.75 / 355,100 |
| 1.0.1.1 | 5029 → 5031 | 1 | 16 | 5 | 2.76 / 357,856 |

Only `ModFamily` matched the latest shift; its earlier 4839 became **4930**, not 5029. `QuestFlags` stayed at 5029 on the latest transition. No consistent direct target emerged. A shared default, indirect index or different representation remains possible. **No schema change.** Before structural trials the same four queries took 4.47/3.06/2.64/2.57 s and 342,412/352,504/352,652/356,812 KiB. Non-structural rows matched byte-for-byte; caches varied.

### Structural controls, not automatic joins

Test one alternative per table without looking at the proposed row pair: first eligible named scalar integer, or first eligible declared-Id-backed foreign key plus the next eligible integer or foreign key. Skip `Id`, placeholders, incompatible layouts, missing anchors, nulls, invalid targets, duplicate keys and low overlap. Pack bounded pairs without hashing away equality; translate foreign components independently. `structural` reports table, fields (`-` for a single integer), retained count, old and new sizes, trace status and translated row. It can coexist with an ordinary join. It is never fed back into the graph, diff, or other hypotheses.

On 1.0.1.1, 103 otherwise unjoined tables yielded proposals (59 pairs, 44 single fields; 143,326 correspondences). The five unresolved in-range tables all translated 5029 to 5029 under these hypotheses: `CharacterEventTextAudio` event/character, `DelveLevelScaling` depth, `GrantedEffectStatSetsPerLevel` stat set/gem level, `GrantedEffectsPerLevel` effect/level and `NPCTalkDialogueSteps` dialogue/step. These are diagnostic counterexamples, not independently verified identities.

`structural_control` hides the source Id and scores against it: table, fields, predicted, correct, moved and recovered moved. Across the four transitions, single fields agreed on 4,407/4,407 predictions including 522/522 moved rows. Pairs agreed on 1,479/1,479 predictions but **zero moved control rows**. The trials overlap across builds. Neither score justifies promoting new keys. Native coverage: `goose/tests/history.goose` and `goose/tests/identity.goose`.

## Phase 3.11: check review candidates against rendered drafts

Build the native CLI and profiler, then compare complete English PoE 2 item exports, not just predicted rows. Use the same CLI for both roots. Keep shell error checking enabled so a failed export cannot masquerade as removed drafts.

```bash
set -e
old="$PWD/.cache/pypoe2/1.0.0.5.3"
new="$PWD/.cache/goose/bounds/client/1.0.1.1"
tools/goose build goose/bench/item_diff.goose --offline -o "$out/item_diff"
"$out/profile" 2 1.0.1.1 "$new" diff 1.0.0.5.3 "$old" > "$out/diff.tsv"
.cache/goose/pypoe --offline --quiet item export --data-dir "$old" --all > "$out/old.wiki"
.cache/goose/pypoe --offline --quiet item export --data-dir "$new" --all > "$out/new.wiki"
"$out/item_diff" "$out/diff.tsv" "$out/old.wiki" "$out/new.wiki" > "$out/impact.tsv"
```

`draft` gives added/edited/removed, predicted/missed (− for removed), metadata ID, old and new rendered bodies (last three JSON, absent body `null`). Compare bytes by metadata ID, not display name, filename or position. `render_summary` counts missed additions and edits, predicted but unchanged drafts and candidates absent from the current export. This parser is for native PoE 2 `item export --all` stdout only. It rejects duplicate IDs and malformed envelopes but cannot detect a missing whole page, a wrong snapshot or filtered input. No live wiki pages are read or edited. Rendered changes are review material, not proof of a release or publication decision.

**Reverse ownership.** The renderer looks up component rows by `BaseItemType`, opposite to the normal dependency traversal. `diff` now checks a declared unique owner reference on both sides against the strict `BaseItemTypes.Id` translation. It compares the integer fields the renderer reads from attribute requirements, armour, weapons, shields and flasks, including component additions/removals. `component_owner` reports component table and current base row. These contribute distance 1 to `review_item` unless already seeded; they do not change graph edges, `affected` or generic identity counts. `unresolved_component` indicates a failed component check; consult table and overlap status too. This is not exhaustive renderer dependency tracking.

| PoE 2 builds | Drafts before → after | Added | Edited | Removed | Missed before → after ownership | Predicted unchanged | Not rendered now |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1.0.0.5.3 → 1.0.1.1 | 1,772 → 1,779 | 7 | 5 | 0 | 5 → 0 | 2 | 55 |
| 0.5.5.10 → 1.0.0.4.3 | 1,678 → 1,772 | 94 | 330 | 0 | 87 → 0 | 774 | 3,360 |

The five latest edits are reduced attribute requirements for Conqueror Plate, Havoc Raiment, Arcane Raiment, Heroic Armour and Corvus Mantle. The original 39 candidates included two unchanged sound-related items and 30 absent drafts. Ownership expanded that list to 69; full rendering narrowed it to 12 actual changes. The larger comparison exposed weapon damage, attack speed and defence misses. **Both comparisons informed the implementation**, not independent holdouts. Still compare all drafts: predicting every observed edit here does not guarantee future coverage.

Native `measure.c`: latest `diff` before ownership 4.31 s / 354,732 KiB, after 4.23 s / 362,400 KiB; earlier pair 12.51 s / 344,980 KiB vs 5.46 s / 356,448 KiB (cache-sensitive). Non-review records matched excluding timing. Latest old/new exports took 4.93/4.56 s, 76,328/77,564 KiB. Comparing those files alone took 10.96/10.84 ms, 8,944/8,932 KiB in two runs. All 436 changed bodies and IDs were independently compared with the export streams and stayed identical after the prediction update. Native suites: `identity`, `history`, `graph`, `item_diff`.

## Phase 3.12: frozen multi-topic render baseline

**Freeze:** `8753dbe5313e66f510759f6dded7a534439b8d87`. For an unseen client, run the following from a clean checkout of that revision **before** changing the schema, renderer or prediction rules. Requires `tools/goose install`, the project Python environment and two complete local PoE 2 snapshots. Keep the two roots unchanged during the run. Replace the example pair with the last known build and the unseen one. Archive the entire printed report directory, including `revision`, predictions, raw drafts, gem audits and the four comparison TSVs. If a new layout prevents a full render, report the failure; do not score partial output or describe a later tuned run as a blind test.

```bash
bash tools/ci/goose-patch.sh 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 \
  1.0.1.1 .cache/goose/bounds/client/1.0.1.1
```

This offline runner builds the profiler, comparator and native CLI, writes `predictions.tsv` **before** rendering either catalog, then scores every emitted draft. The native CLI does not implement full passive export yet; passive inputs use this checkout's Python renderer. All comparisons are native. English item and modifier streams use native `--all` stdout. Public gem `.wiki` files are joined in filename order with one blank line between drafts; filenames are not identities. The audit's internal-only records are not public drafts. Full outputs can include content marked for review. These are differences between generated drafts, not proposed edits to live pages.

`item_diff DIFF_TSV OLD_STREAM NEW_STREAM [item|mod|passive|gem]` preserves the old summary and body format if the optional topic is omitted. Explicit topics add `field` records for **edits**: JSON draft key, field, old and new JSON values, then either `unresolved` or table, column, old row, new row and old/new DAT values (JSON). Rows are zero-based, build-local. Fields compare trimmed rendered values, including multiline gem tables; `null` means absent, `""` present but empty. The `draft` record remains the byte comparison, including formatting. This parser accepts the exporter envelopes, not arbitrary wiki markup. Additions/removals have complete draft bodies rather than per-field records.

`review_source` gives table, distance, current row and JSON Id. Modifiers and passives match the exported `id` to `Mods` and `PassiveSkills`. Gem identity is the exact metadata path plus `#gem_effect_id` when present. Match a gem prediction through its base item, `GemEffects.Id` variant or `GrantedEffects.Id` skill. Gem `not_rendered = -1` means unavailable because these three source sets overlap. `component_change` gives table, column, old/new component rows, current base row and old/new DAT values. Source attribution requires both a known renderer mapping and a matching changed cell. A list or foreign key is evidence at column level, not proof about a specific element. No source is fabricated for derived text, topology or untracked inputs.

### Retrospective scores: 1.0.0.5.3 → 1.0.1.1

| Topic | Drafts old → new | Added | Edited | Missed | Predicted unchanged | Fields with evidence / changed | Native comparison ms / peak KiB |
|---|---|---:|---:|---:|---:|---:|---:|
| Items | 1,772 → 1,779 | 7 | 5 | 0 | 2 | 7 / 7 | 12.91 / 9,108 |
| Mods | 18,698 → 18,770 | 72 | 192 | 28 | 10 | 238 / 372 | 127.56 / 39,904 |
| Passives | 9,569 → 9,582 | 13 | 66 | 22 | 0 | 101 / 197 | 51.16 / 21,968 |
| Gems | 1,383 → 1,385 | 2 | 65 | 13 | 179 | 11 / 117 | 38.97 / 19,152 |

No draft removals. **359/422** changed drafts predicted; full rendering found the other 63. Of 693 changed fields, 357 have column evidence. Example: `SpellDamage1.stat1_min` 9 → 14 matches `Mods.dat.Stat1Min` row 1427 on both sides, but the accompanying formatted `stat_text` remains unresolved. All 28 missed modifier drafts changed only `stat_text`. Missed passives include 11 connection and 11 stat-text changes; missed gems include skill sections and progression data. The graph is not a safe filter for skipping renders. Next investigate stat-description inputs and passive graph files rather than adding ad hoc ID matches.

`measure.c` times above are for comparing previously rendered streams, excluding exports and compilation. Expanded profiler: 4.30 s / 365,604 KiB vs 4.23 s / 362,400 KiB before added evidence. Existing non-timing graph records matched. Previous item-only comparison 10.96 ms / 8,944 KiB. Native modifier exports old/new 0.98/0.74 s, gem exports 2.43/1.93 s; Python passive exports 5.41/4.99 s. Repeated comparisons were byte-identical. Independently checked every changed draft, field value and reported DAT coordinate against the original exports and graph records. Native tests in `goose/tests/item_diff.goose` and `goose/tests/identity.goose`. This pair informed development; it is **not** a holdout. No newer local snapshot was available when the rules were frozen.

## Phase 3.13: renderer inputs beyond the DAT graph

**Freeze `9b95e3d7` for the next unseen pair**, using the same offline procedure as 3.12. Keep `8753dbe5` as the original baseline. The new PoE 2 `diff` adds review candidates, not general graph edges, identity promotions or claims of field attribution. The following supplemental records use zero-based rows:

- `rule_input`: CSD path, current Stats row, referring table and current row. Compare parsed English rules (including bounds, compound IDs, modifiers and suppression) in the seven shared files listed by `rule_paths`. Follow current incoming references from modifiers, passives and granted-effect stat sets. This deliberately overpredicts when a renderer uses a different domain, override or roll. It does not resolve every include or skill-specific description.
- `tree_input`: previous and current PassiveSkillTrees rows, then graph node ID. Require unique nonempty tree IDs on both sides. Compare ordered links after merging duplicate nodes, dropping dangling targets and adding reverse links. This checks numeric adjacency, not layout, isolated membership or changes to the DAT identity of a target with the same graph ID.
- `level_input`: owner table and current row. Join GrantedEffectsPerLevel by translated GrantedEffect and Level, and GrantedEffectStatSetsPerLevel by translated StatSet and GemLevel. Require unique pairs and aligned owner IDs; check additions, removals and named non-reference values. Propagate review through stat sets → effects → gem variants, including secondary skills. Existing graph distances take precedence; supplemental steps start at one.
- `unresolved_input`: failed supplemental check, e.g. unreadable graph, changed tree order or ambiguous level keys. Inspect table availability and overlap separately. A clean run is not proof of exhaustive coverage.

### Retrospective replay: 1.0.0.5.3 → 1.0.1.1

| Topic | Changed drafts | Misses before → after | Predicted unchanged before → after |
|---|---:|---:|---:|
| Items | 12 | 0 → 0 | 2 → 2 |
| Mods | 264 | 28 → 0 | 10 → 10 |
| Passives | 79 | 22 → 0 | 0 → 1 |
| Gems | 67 | 13 → 0 | 179 → 180 |

**359 → 422 of 422** predicted, with 191 → 193 unchanged drafts flagged. The 55 item candidates absent from public drafts remain separate. The final gem miss was a capitalization change in a shared description. This pair informed development. Do not skip full renders. Reused the complete 3.12 streams and comparator; verified all draft bodies and 693 field records unchanged, including the same 357 with column evidence. Graph records outside review, supplemental inputs and timing matched. No `unresolved_input` records on this pair.

Native `measure.c` single runs for `diff` alone: baseline 4.44 s / 365,712 KiB; expanded 5.34 s / 460,932 KiB; releasing each UTF-16 buffer before reading the other side 5.26 s / 435,224 KiB with identical non-timing output. Native suites `render_inputs`, `graph`, `identity`, `history`, `item_diff`: 26 tests, 172 assertions. Next: measure on an unseen patch before tuning, then investigate the 180 unchanged gem predictions without losing changed drafts.

## Phase 3.14: gem review precision and supporting field inputs

No newer local snapshot was available. For the next unseen patch, run the 3.12 procedure on **both `9b95e3d7` and `fd0202f3`** before tuning, retaining separate outputs. The following replay used the saved complete 1.0.0.5.3 → 1.0.1.1 streams, not a holdout.

The gem renderer reads `GemTags` names and IDs, not the stats referenced by a tag. A change to the category of `fire_skill_gem_level_+` reached 147 variants via one tag. `ignored_path` reports a GemEffects row where all shortest paths at depth two ran through indirectly affected tags. Direct changes, competing paths and supplemental ownership still count. This only filters review candidates, never the `affected` graph. Removing this path alone missed Living Bomb: its changed quality bonus had been predicted by coincidence.

The profiler now checks `GrantedEffectQualityStats` by unique translated `GrantedEffect` on both sides, comparing ordered standard and alternate stat references through the Stats translation and their permille values directly. `quality_change` reports current effect row, old/new quality rows, column and JSON values. `quality_input` reports the owner and old/new rows for membership changes (−1 absent). An unavailable or ambiguous join emits `unresolved_input` and disables tag pruning. This check does not cover every quality-related column.

| Retrospective metric | 3.13 | 3.14 |
|---|---:|---:|
| Changed drafts predicted | 422/422 | 422/422 |
| Unchanged gem drafts flagged | 180 | 37 |
| Unchanged drafts flagged, all topics | 193 | 50 |
| Direct field evidence | 357/693 | 357/693 |
| Additional fields with supporting inputs | — | 142/693 |

`field_input` in the explicit-topic comparison gives the JSON draft key, derived field, related slot or `skill_id`, source table, column, old/new rows and old/new DAT values. For example `SpellDamage1.stat_text` has input `stat1_min` from `Mods.dat.Stat1Min` row 1427, 9 → 14. These are **supporting inputs**, not proof of rule selection or exclusive causality. Keep the original `field` status; count distinct draft/field pairs, not records. The 249 records cover 97 modifier, 41 passive and four gem fields. Gem evidence currently requires the primary skill and standard quality columns. 194 changed fields still have neither kind of evidence.

All original draft bodies and field records matched byte-for-byte; each supporting record was checked against the direct slot evidence or the primary skill and changed quality cell. Native `measure.c` single runs: profiler 5.26 s / 435,224 KiB before, 5.18 s / 431,272 KiB after. Modifier comparison 128.38 → 135.07 ms (39,872 → 39,912 KiB), passive 51.28 → 55.25 ms (22,088 → 22,100 KiB). Five native suites (`graph`, `identity`, `history`, `render_inputs`, `item_diff`): 29 tests, 189 assertions. No original Python cases were reclassified.

## Phase 3.15: offline editor review

Run `tools/ci/goose-patch.sh` as in 3.12 from a clean checkout. The final **`review.html`** is a single, shareable file: open it locally without a server or game installation. It contains complete generated wiki drafts, including review-only content; check before sharing. Search across names, IDs, markup and sources, select a topic or change type, or choose **unlinked fields** to see drafts with at least one field lacking evidence. Counts within sections refer to the unfiltered run. Expand an entry for side-by-side changes and full draft markup. Unchanged predictions are a separate list, not edits. The report never reads or publishes live pages.

To regenerate just the HTML from the four explicit-topic TSVs produced by this revision, with `out` pointing to the run directory:

```bash
tools/goose build goose/bench/patch_report.goose --offline -o "$out/report"
"$out/report" 1.0.0.5.3 1.0.1.1 "$out/item.tsv" "$out/mod.tsv" "$out/passive.tsv" "$out/gem.tsv" > "$out/review.html"
```

Supply the correct build labels and four streams from one run. The report checks record shapes, grouping, membership counts and summary totals; it cannot detect mislabeled builds or an entire draft missing from both exports. All values are escaped, including wiki markup. The earlier TSVs without `unchanged` IDs cannot reproduce the list. Re-run the comparator on saved raw exports instead.

- `unchanged` contains the JSON key of a predicted, byte-identical public draft. `tree_source` in the profiler associates current PassiveSkills rows with changed PSG node IDs. `field_context` contains JSON draft key, field, then `PSG` and node ID or CSD path and current Stats row. Context means a linked input changed, **not** that a selected rule, tree number or exact rendered sentence was proven. Multiple inputs can match. Existing direct and supporting records are unchanged.
- `non_render_edit` identifies a table and current row whose non-opaque edits were confined to `ActiveSkills.AiScript` / `AIFile`, `ItemVisualIdentity.InventorySoundEffect` or `Stats.Category`. These do not independently seed the four-topic review. The complete integrity graph and its `affected` traversal still include them. A separate traversal retains other paths, additions, mixed edits and supplemental ownership.

**Replay, 1.0.0.5.3 → 1.0.1.1.** All 422 changed drafts remained predicted. Unchanged rendered predictions fell from 50 to 28 (items 2, modifiers 0, passives 1, gems 25), or 93.8% precision among rendered candidates. The 55 unrendered item candidates are separate. The 693 changed fields comprise 357 direct, 142 additional supporting, 84 additional context-only and 110 without links (102 gem, 8 modifier). The first graph predecessor is not necessarily the only explanation. Thirteen unchanged gem variants traced to `ActiveSkillTypes`, which the renderer reads for attack, spell and warcry properties; do not suppress the whole column.

Native `measure.c` single runs: original profiler 5.18 s / 431,272 KiB, expanded 5.38 s / 417,788 KiB. HTML generation alone 11.64 ms / 5,532 KiB. Fresh end-to-end exports produced byte-identical HTML and four TSVs compared with the replay. Verified complete field values, draft bodies and unchanged IDs against the HTML; exercised search, filters and reset in headless Chrome. Six native suites (`graph`, `identity`, `history`, `render_inputs`, `item_diff`, `patch_report`): 33 tests, 214 assertions. No Python cases reclassified. No newer local snapshot was available. Freeze `6269b7a2` alongside the earlier revisions for the next unseen patch; compare before tuning. Continue full rendering.

## Phase 3.16: offline dependency explorer and gem traces

`tools/ci/goose-patch.sh` now supplies `"$out/predictions.tsv"` as the optional final argument to the 3.15 HTML generator. Use the same run as the comparison TSVs. Without that argument the report still has previews and the original evidence, but no dependency browser. No network or publishing step. The interactive additions require JavaScript.

- Edited cards preview changed rendered lines (unchanged occurrences cancel), falling back to changed field names. These are abbreviated draft comparisons, not interpretations of balance or buff/nerf classifications.
- **Dependencies** opens the current-build neighborhood of review rows and the primary and additional granted skills referenced by reviewed variants. Follow outgoing and incoming links by column and element. Boundary rows have partial adjacency. `review_link` records source table/row, column, element and target table/row. Repeated elements survive; an edge between roots appears once.
- **Related skill edits** follows variant → granted skill → active skill or stat set. `level_change` gives level table, current owner, level, column, old/new rows and JSON values for changed matched cells. Level membership still only flags the owner. Related edits are draft context, not proven field attribution: command redirects, section selection and translation rules can differ. The unlinked-field filter retains its previous meaning.

Replay 1.0.0.5.3 → 1.0.1.1 using saved full exports: 16,938 reference occurrences, 1,003 level changes, 78 ownership paths across 56 gem drafts. Chrome showed 328 edit previews and 422 draft dependency buttons; checked navigation, search, topic, missed and reset. All four comparison TSVs matched byte-for-byte; pre-existing profiler records matched excluding graph timing. Native profiler single runs 5.63 → 6.10 s, peak 420,612 → 410,680 KiB; HTML generation median of three 11.11 → 23.33 ms, max peak 5,572 → 14,836 KiB. HTML 1.6 → 3.1 MiB. Native `graph`, `render_inputs`, `patch_report`: 13 tests, 88 assertions; no Python inventory reclassification.

## Phase 3.17: numerical export audit (PoE 2, English)

`tools/ci/goose-patch.sh` now writes `old.audit.tsv` and `new.audit.tsv` independently of change prediction. To check a single build against saved complete drafts:

```bash
tools/goose build goose/bench/export_audit.goose --offline -o .cache/goose/export-audit
.cache/goose/export-audit "$patch" "$client" "$out/new.item" "$out/new.mod" "$out/new.passive" "$out/new.gem"
```

This is a consistency check, **not** an independent gameplay oracle. The reader shares the schema, DAT decoding and draft parser but does not invoke renderers or consume prediction results. Supply the correct exports for the build. Only present, mapped fields count. `covered` counts drafts with at least one attempted check, not fully verified drafts. Require four `audit_summary` rows and successful exit. Review `disagreement` or `no_source` rows (topic, field, JSON ID and value, table, row, column, list element, raw number, scale; -1 scale means reciprocal attack interval), and `level_disagreement` / `level_no_source` (same through column, then gem level). Findings are advisory. A list of costs counts as one ordered comparison.

- Base dimensions and drop level, equipment component values by BaseItemType, mod level/domain/generation type, stat ranges and positional weights. Passive values follow direct Stats then BuffTemplates.Buff_StatValues: Thaumaturgic Generator's 5000 and Primal Bounty's 3 are not the unused zeroes in Stat2Value.
- Gem size, crafting level, normalized weights and cast time. The export contract uses CraftingLevel, **not** Tier (727 differences on 1.0.1.1); this does not establish UI semantics. `weight_total` flags Sevira's Wrath: raw strength 50 of total 50 → 100%. For `gem_levels`, independently join by effect, primary stat set or experience type and exact level. Check cost amounts/multiplier, cooldown, stored uses, flat spirit reservation, attack speed and damage multipliers, and level requirement. `unchecked_level_fields` counts other progression entries (10,531 calculated attribute requirements and 400 durations on the new build). Static properties, omitted values, text, slot identities and the choice of exported skill ID aren't validated here.

| Build | Item | Mod | Passive | Gem | Total matched | Disagreements / missing sources |
|---|---:|---:|---:|---:|---:|---:|
| 1.0.0.5.3 | 9,111 | 131,041 | 10,263 | 28,723 | 179,138 | 0 / 0 |
| 1.0.1.1 | 9,132 | 131,450 | 10,302 | 28,731 | 179,615 | 0 / 0 |

Native `measure.c` single runs, header/component checks → with progression: old 567 ms / 62,672 KiB → 646 ms / 77,728 KiB; new 563 ms / 62,636 KiB → 627 ms / 79,824 KiB. Original counts preserved plus 22,768 progression checks each. Mutating size_x, stat1_min, passive stat1_value, cast_time and a level cost to 99999 in scratch copies detected all five. Native `export_audit`: four tests, 24 assertions, no Python inventory reclassification. Next: verify identities and omissions from source to draft; separately test derived requirements and translations against independent observations.

## Phase 3.18: reverse modifier and passive audit

Same command as 3.17. `coverage_summary` counts source membership and **raw** stat coverage separately from numeric equality. Require two coverage summaries as well as four numerical summaries. The audit checks every Mods row and both PassiveSkills and AlternatePassiveSkills, excluding absent passive pages with empty ID/name, `[DNT` or `[UNUSED` names or the alternate parser's five excluded ID prefixes. It checks the identities, order and presence of linked values within matched drafts. Mod slots are packed in link order, passive buffs append IDs from BuffDefinitions and amounts from BuffTemplates, alternate passives have ranges. This also adds 426 numerical checks per build (137 alternate ranges and 76 pairs of random-stat counts). Missing pages are counted once rather than counting their slots. `missing_draft`, `extra_draft`, `missing_stat`, `wrong_stat`, `extra_stat` and `missing_value` identify discrepancies; absent zeroes are counted separately.

| Build | Mod IDs | Passive IDs | Absent eligible drafts | Missing nonzero amounts | Wrong IDs | Blank public mod drafts |
|---|---:|---:|---:|---:|---:|---:|
| 1.0.0.5.3 | 28,327 | 10,400 | 0 | 0 | 0 | 1,066 |
| 1.0.1.1 | 28,402 | 10,439 | 0 | 0 | 0 | 1,064 |

`public_without_text` is one **lead per public slot**, not one error per page: topic, draft ID, source row, stat ID, packed slot, classification. 1.0.1.1: 207 `buff_linked` (including MonsterAuraLifeRegen1), 130 `suppressed` via client no_description, 1,002 `no_rule`, 70 `no_matching_text`, 78 `matching_rule`. `partial_inputs` and `unchecked` are also possible. Only the primary domain file and includes are considered; no proof of actual display, no custom/fallback renderer or in-game check. The auditor shares the CSD reader and rule selector. Six chest effects and nine vault keys have nonzero stats with rules but no matching nonempty template. All 78 matching slots across 49 drafts had zero ranges on both builds. A nonempty stat_text does not prove that each contributor appeared. No public passive slots on blank drafts in this replay.

Native `measure.c` single runs: old 0.65 s / 77,728 KiB → 2.09 s / 128,600 KiB, new 0.63 s / 79,824 KiB → 1.89 s / 129,580 KiB including primary CSD loading. Prior numerical totals unchanged except the added alternate checks. Scratch replay caught a removed modifier, changed modifier ID field, dropped minimum, missing passive stat ID and missing alternate maximum. `export_audit` native suite: 7 tests, 46 assertions, no Python inventory reclassification. Not covered: whole-item or gem membership, partial descriptions, hidden mechanics and gameplay semantics.

## Phase 3.19: numbered gem drafts and blank-rule evidence

`gem export` and Python `gem package` now use the numbered Item layout from Project-Path-of-Exile-Wiki/PyPoE (reference `513b08e`), retaining variant IDs and current client-derived values. See [wiki drafts](../guides/poe2-skill-rendering.md#wiki-drafts). Use the same exporter revision on both sides of a patch diff. The numerical checker reads both old compact tables and numbered drafts. The internal gem report still uses the compact projection; run the independent checker on the actual `.wiki` files too.

On 1.0.1.1 all 1,385 Goose drafts matched Python byte for byte, including 369 review flags. The previous `gems.json` was identical. An independent comparison checked 65,301 progression rows, section text and eight fixed levels above one. The numerical TSV was unchanged (28,731 gem matches, no disagreements or missing sources). `gem inspect` found no differences on its own Fireball draft. Single native full exports: 7.33 s / 381,644 KiB compact, 5.89 s / 398,056 KiB numbered; different cache warmth, not a speedup claim. `gem_format` with real files: 1,445 passed. Python gem suites: 191 passed. No Python inventory reclassification.

The 3.18 `no_matching_text` classification now separates `empty_template` from `unmatched_conditions`. `blank_rule` gives modifier ID, packed slot, stat, min, max, primary search file, classification and rejected alternatives. For each rejected candidate, the first failed operand is `stat=value:low..high` (`!` negates the interval, `missing` is tested as zero, open endpoints use signed i64 extrema). The search file can include other files. This is diagnostic evidence, not an instruction to fabricate text.

Both 1.0.0.5.3 and 1.0.1.1 have the same 15 nonzero slots with unmatched conditions. Six Barrel of Spiders / Weylam's War Chest variants have rarity 1–3 but monster count zero and no pack count; the rules require a positive count. Nine vault keys use reliquary sets 12–19 or 25; the available rules accept only 20–24. No explicit empty template was selected. All 78 slots with a matching rule still have zero ranges. Check actual in-game or editor evidence before changing any export. Native auditor single runs with range evidence: old 1.69 s / 134,012 KiB, new 1.72 s / 136,896 KiB; numerical counts unchanged from 3.18. `export_audit`: 10 tests, 61 assertions.

## Phase 3.20: partial descriptions, gem source coverage and editor review

`tools/ci/goose-patch.sh` now supplies the new audit to `patch_report` after predictions. Choose **Correctness checks** or **review** in the offline HTML. Findings include unchanged drafts and are separate from patch-change counts. The audit must match the new patch and end with the gem summary. The old report invocation without an audit still works.

For nonblank modifiers, `partial_rule` records ID, slot, stat, range, primary file, status, evidence and draft wording for actionable cases. Check complete rendered lines (including compound inputs) rather than numeric substrings. The checker uses the shared client selector, number rendering and keyword links; this is not an independent translation engine. Buff-linked inputs and zero ranges are excluded. Check nonpublic stats when a comparable line exists too: Strength is an example. On 1.0.1.1, 20,660 of 22,792 examined slots matched; 2,062 had no primary rule, 60 were suppressed, seven were unchecked, and three had unmatched conditions. These categories are not interchangeable. No expected comparable line was missing. On 1.0.0.5.3, 20,608 of 22,739 matched.

The 15 previous blank-description leads persist. Both patches also have three nonblank strongboxes with rarity 3, zero monster count and missing pack count. Their descriptions already name Dario, Ixtolatl or Mahuatzi and waves of guards. Check in-game evidence before changing any wording. The editor view deduplicates failed operands, not the underlying TSV.

The reverse gem pass starts at each skill draft's granted effect, resolves actual visible levels from client rows and experience type, sums implicit flags, constants, resolved and additional values, and checks nonzero totals against static or level slots. Static values are checked at each eligible level, not counted as distinct fields. Primary standard quality uses raw per-mille amounts. `gem_stat_gap` uses level -1 for quality. Secondary effects, alternate quality prose, missing entire gem drafts, extra draft-only slots and the correctness of the draft's effect selection are not proven by this pass. In particular Detonate Minion is a single-level gem even though its skill has more rows.

Attribute requirements use raw weights and the XP row, with the offset calculated in tenths; duration uses summed source milliseconds. On 1.0.1.1 this checks 10,531 attributes, 400 level durations and 142 static durations. No previously parsed progression properties remain unchecked. Compact and numbered 1.0.1.1 inputs produced identical audit TSVs.

| Patch | Numerical matches across topics | Primary stat-level matches | Quality matches | Numerical differences / missing sources / reverse gaps |
| --- | ---: | ---: | ---: | ---: |
| 1.0.0.5.3 | 190,637 | 124,342 | 513 | 0 / 0 / 0 |
| 1.0.1.1 | 191,114 | 124,410 | 513 | 0 / 0 / 0 |

Native full audit single runs on numbered drafts: new patch 1.01 s / 136,936 KiB before, 1.12 s / 147,444 KiB after; old patch 1.21 s / 144,924 KiB after. Additional coverage costs time and memory. In disposable copies, removing one Essence line while retaining another, replacing Strength, deleting static, level and quality amounts, and changing one attribute and two durations raised the HTML count from 18 to 26 as expected. Native tests: export_audit 15 / 85 assertions, patch_report 4 / 24. No Python cases reclassified.

## Phase 3.21: gem descriptions and read-only wiki reconciliation

`tools/ci/goose-patch.sh` now runs `goose/bench/gem_semantics.goose PATCH ROOT NUMBERED_GEMS` on both sides. The offline report accepts the new semantic TSV after the numerical audit. Choose **Gem descriptions**. **review** means an expected line wasn't found; **alternate** means an AltStats line not accounted for by the checked standard lines appears in `quality_type1_stat_text`. This is a question about how the wiki represents quality, not proof of the effect's in-game availability. Do not remove lines or publish based on this alone.

The checker traces primary, granted and command effects, including cleric actions, visible children and their inherited inputs. It compares exact visible lines in the combined summary, standard quality text and individual level fields. It shares client loading, level sampling, group selection and keyword links. For supported single-operand templates and simple damage pairs, separate integer arithmetic verifies signs, scaling, ranges, rounding and 20% quality. Other comparable lines use shared rendering; those are presence checks, not independent arithmetic. `gem_line_gap` records the draft, scope, effect and set rows, stat, calculation path and expected text. `gem_alt_line` preserves the draft and wording. Missing operands, empty templates and unsupported candidates can be skipped. This is not exhaustive: e.g. identical wording in another section can satisfy a combined-text check, and an effect with no matching group is not proof of a missing line. The pass is for numbered drafts only.

| Patch | Skill drafts | Primary | Secondary | Standard quality | Level lines | Independent arithmetic (subset) | Missing | Skipped candidates |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.0.0.5.3 | 1,340 | 3,086 | 1,552 | 518 | 9,478 | 11,912 | 0 | 589 |
| 1.0.1.1 | 1,342 | 3,095 | 1,556 | 518 | 9,518 | 11,925 | 0 | 591 |

Both patches produced the same 338 alternate lines across 325 drafts. A fresh export was byte-identical to the previous numbered drafts. Native semantic pass alone: 0.87 s / 141,840 KiB old, 0.91 s / 144,408 KiB new, single warm runs; separate from 3.20. Five deliberate edits to copies (Fireball damage, explosion radius, standard quality, Infernal Hound command and Flame Wall level 18) produced six gaps because one changed damage line was expected by two sets. Native semantic and report suites: 7 tests, 45 assertions. No Python inventory reclassification.

### Live sample (explicit opt-in only)

```sh
python -m tools.wiki_gem_review --data-dir CLIENT --binary .cache/goose/pypoe Spark Fireball 'Flame Wall'
```

This queries up to 20 public page titles in one GET. `--snapshot RESPONSE.json` instead of titles replays a saved MediaWiki formatversion 2 query response (revisions with IDs and main-slot content) without a network request. Each page is compared by metadata ID and revision using offline native `gem inspect`. JSON lines contain raw differences or a skip reason. Do not interpret field counts as error counts. The patch workflow remains offline.

The later native review workflow in phase 3.23 is preferred for immutable
snapshot directories, but is not a drop-in replacement for this historical
helper: the Python command follows MediaWiki redirects, accepts a single
`--snapshot` and custom `--binary`, and emits per-page JSONL differences or
skip reasons; the native workflow does not follow redirects and writes
revision-keyed report files and TSV diagnostics. Retain the Python helper
while those contracts differ. Separately, the shipped Python `gem inspect`
command remains the executable reference; the optional Linux Goose build
is not an installed-wheel replacement.

A selected sample of 12 pages yielded 84 differences against 1.0.1.1. All 12 had quality differences (wiki lower endpoint at 1% vs draft 0%, plus extra wording), missing variant IDs and wiki-only release metadata. Shield Charge revision 150628 had reordered static slots, identical ID/value pairs. Spark 155295 and Fireball 150406 had projectile text from alternate stats alongside the standard effect in the drafts. Fireball also displays level 1 vs tier 3 damage minima. Flame Wall 150410 level 18 says 45 vs draft 45.1 Fire damage per second (2,703 per minute, 45.05 rounded to one decimal). Verify tooltip and editorial conventions before changing output. Other sampled revisions: Lightning Arrow 155272, Raise Zombie 150584, Comet 150326, Ice Nova 155268, Leap Slam 150503, Arc 150255, Frostbolt 150429 and Snap 150651. This sample is not a wiki-wide error estimate.

## Phase 3.22 — Advanced Thaumaturgy (Goose only)

Standard quality remains in `quality_type1_stat_text` and its numbered slots. `AltStats` belongs in `advanced_thaumaturgy_stat_text`, supported by Module:Item revision 140227. No Python exporter changes. The broader patch script still uses Python for passive drafts; the following workflow does not. Supply a fresh output directory and raw wikitext saved from Advanced Thaumaturgy (tested with revision 137584).

```sh
out=$(mktemp -d .cache/goose/thaumaturgy.XXXXXX)
tools/goose build goose/main.goose --offline -o "$out/pypoe"
tools/goose build goose/bench/gem_semantics.goose --offline -o "$out/check"
"$out/pypoe" --offline --quiet gem export --all --data-dir "$CLIENT" --output-dir "$out/gems"
awk 'FNR==1 && NR>1 {print ""} {print}' "$out/gems/"*.wiki > "$out/all.gem"
"$out/check" "$PATCH" "$CLIENT" "$out/all.gem" "$ARTICLE" "$out/thaumaturgy" > "$out/audit.tsv"
```

The optional last two arguments produce a table fragment `.wiki`, `.review.tsv` and a semantic graph overlay `.edges.tsv`. The overlay uses a known passive ID and gate stat, not an inferred DAT foreign key. Follow the draft ID to granted effect, quality row, stat set and permille amount. `AltApplyToStatSets` uses local indices (0 primary, 1 first additional); -1 in the output means no explicit selector. Invalid references are findings. This checks bounds and missing references, not whether the developer intended a different valid target. The wiki field itself does not carry stat-set IDs.

The table is a review draft, not a publication command. Preserve wiki link aliases, compare visible wording ignoring link markup, ASCII case, dash and break styles, and flag unequal text. Client-only names do not prove availability. Review unmatched names, annotations such as command labels and release status before editing. The input parser targets this article's one-line rows, not arbitrary MediaWiki markup. Only replace the table, never the surrounding article.

1.0.0.5.3 and 1.0.1.1: 325 drafts, 338 checked Gemling lines, 343 graph edges, 319 distinct names. Replaying pre-fix drafts detected all 338 missing dedicated lines and 325 contaminated drafts; fresh exports have zero of either. Other numbered fields on 1.0.1.1 were byte-identical. Revision 137584: 143 normalized matches, 110 changed descriptions, 66 client-only and two wiki-only names (Galvanic Shards and Shockburst Rounds). The 1.0.1.1 semantic pass went from 0.95 s / 144,432 KiB to 1.12 s / 144,368 KiB including table and overlay output. Export timings varied with disk load (before 2.29–4.83 s, after 2.75–7.17 s, peak 392,620 vs 394,068 KiB); no speed claim.

Native-only test inventory: `skills::test_local_client` (Ice Nova split), `semantic::test_thaumaturgy` (normalization, IDs, target bounds), `semantic::test_thaumaturgy_table` (aliases, deduplication and conflict rejection). No existing pytest cases reclassified.

## Phase 3.23 — Native patch drafts, acquisition evidence and wiki snapshots

Supersedes 3.22's Python requirement. `tools/ci/goose-patch.sh` now renders all four numbered draft streams in Goose. The new `goose/bench/passives.goose PATCH ROOT OUTPUT` entry point is the English PoE 2 patch renderer, **not** a port of image extraction, publishing or every historical layout. Native drafts matched the saved Python streams byte for byte: 9,569 on 1.0.0.5.3 (715 ms / 101,436 KiB) and 9,582 on 1.0.1.1 (732 ms / 100,840 KiB). Timing excludes compilation. The previous renderer was not retimed.

For standalone table review, use the commands in 3.22 with the following replacement for the last command:

```sh
tools/goose build goose/bench/passives.goose --offline -o "$out/passives"
"$out/passives" "$PATCH" "$CLIENT" "$out/all.passive"
"$out/check" "$PATCH" "$CLIENT" "$out/all.gem" "$ARTICLE" "$out/thaumaturgy" "$out/all.passive" > "$out/audit.tsv"
```

Passives enable the lookup of a unique active Gemling gate by stat ID and value rather than the 3.22 fallback ID. Missing, disabled or duplicate gates stop verification. The graph overlay matched the previous 343 links exactly. Patch mode writes `SIDE.gem.routes.tsv` and `SIDE.gem.grants.wiki` even without an article. The second file is a derived table of 96 ascendancy passive-to-skill links, not a list of independent gems. Extended review ran in 0.90 s / 147,928 KiB and 0.98 s / 150,524 KiB respectively.

Routes are variant-specific evidence. `crafting` requires a positive crafting level and at least one crafting type; `passive` requires a matching granted effect ID. Neither proves live availability or eligibility for quality. `unresolved` is not a removal recommendation. Among 64 client-only Gemling names, 57 have at least one crafting candidate, three have passive evidence and four have neither: Spectre, Summon Companion, Sulphite Grenade and Voltaic Barrier. Check variants separately for Rending Dash and Fragments Of The Past. After resolving the wiki redirects in revisions 148949 and 148944 against ammunition skill IDs, all 255 entries map to a client skill: 144 normalized matches and 111 differences. No publication step.

Read-only review (Bash, curl transport, Goose parsing and comparison; no Python):

```sh
snapshot=.cache/goose/arc-snapshot
tools/ci/goose-wiki-review.sh "$CLIENT" "$snapshot" Arc 'Galvanic Rounds'
tools/ci/goose-wiki-review.sh "$CLIENT" "$snapshot"  # offline replay
```

Use a new snapshot directory for each fetch. Ten titles per batch, two-second delay between batches, bounded retries and maxlag. `PYPOE_GOOSE_BIN` optionally selects an existing native executable. The printed review directory contains `pages.tsv`, revision-keyed source and inspection JSON, `unmatched.tsv` for missing, redirected or ambiguous articles and `failed.tsv` on inspection failure. The fetcher does not follow redirects or write to the wiki. Twelve saved articles replayed successfully; fresh checks on Arc and both ammunition skills used revisions 150255, 151280 and 151301. A field difference can be editorial or formatting only.

Native inventory: `passive_graph::test_passive_icons`, `semantic::test_wiki_snapshot`, `semantic::test_availability`. No Python tests reclassified. A mutated copy with the gate removed was rejected. Both extended and patch-mode semantic results agreed on 1.0.1.1.

## Phase 3.24 — Catalogue review and extended acquisition evidence

Patch mode runs `gem_semantics PATCH CLIENT SIDE.gem --sources SIDE.passive SIDE.mod SIDE.item`. Additional outputs are `SIDE.gem.sources.tsv` (effect, relation, source, via) and `SIDE.gem.items.wiki` (base item implicit grants). Routes retain the first available classification, not all edges. Item grants require the implicit mod ID; do not infer named unique ownership from a loose modifier. Expedition recipes use BaseItemTypes rewards; records with DisabledText are not used to establish a route. Additional effects and commands are links, not guarantees of acquisition. The graph does not prove trigger conditions, monster/companion availability or unique item ownership.

1.0.1.1: 779 crafting, 94 passive, 29 Expedition recipe, 3 item implicit, 2 linked effect, 148 modifier only, 287 unresolved. Of the four previously unexplained Gemling candidates, Voltaic Barrier is linked to two recipes. Both patch semantic TSVs remained byte-identical. Standalone semantic checks with the extra streams took 1.12 s / 171,460 KiB on 1.0.1.1 and 1.12 s / 168,788 KiB on 1.0.0.5.3 (previous check with table output 0.98 s and 0.90 s, not identical workloads).

From the repository root, with `out` the patch comparison output directory:

```sh
export PRIOR_GEMS="$out/old.gem"  # optional; an earlier export, not ground truth
snapshot=.cache/goose/catalogue-snapshot
tools/ci/goose-wiki-review.sh --catalogue 1.0.1.1 "$out/new.gem" "$snapshot" --fetch
tools/ci/goose-wiki-review.sh --catalogue 1.0.1.1 "$out/new.gem" "$snapshot"  # offline
```

Forty titles per batch. This covers the names from the skill-route stream, not every wiki alias or every support-only variant. Inspect `review.pages.tsv` and `review.unmatched.txt` alongside `review.html`. The latter text file includes all unmatched drafts from the supplied stream. No redirects followed. Match only a unique explicit metadata/skill pair, same class and progression format, respecting explicit effect IDs. Same-format raw numbered fields only. Equivalent complete static pairs suppress permutations. Different stat IDs in the same slot are association reviews, not direct numeric comparisons. `review.numbers.tsv` checks the same field on the same older effect and, where applicable, the same stat ID. It cannot prove a particular game version was the wiki source. `review.tables.tsv` inventories literal wikitables with headers and at least three row separators, not Lua or transcluded tables. Manual review required. Never publish from this report.

1,303 titles / 33 batches: 1,212 compared, 91 unmatched. 7,468 field flags (including 1,212 identity and 2,301 preserve), 136 scalar differences on 18 pages, 109 consistent with previous client; 94 other numeric slots had changed or absent stat identities. Seven literal table candidates. Replay measured 0.57 s / 18,440 KiB without prior data, 0.64 s / 27,932 KiB with it. All six output files reproduced byte-for-byte across prior-aware runs. Native inventory additions: `articles::test_catalogue_fields`, `semantic::test_skill_sources` (no Python reclassification).

### Phase 3.25 — historical holds, visible descriptions and entity evidence

Offline replay of the same 33 batches, not a fresh wiki crawl. `review.holds.tsv` protects 101 historical articles (removal version or explicitly out of game) and flags Ricochet III's named disable notice (revision 62069). A legacy trade notice can also cause a hold; `drop_enabled=false` alone cannot. A hold is an editorial precaution, not proof of unavailability. Preserve all comparisons but exclude held pages from the numeric filter. Of 136 numeric fields, 24 held, 89 unheld match the prior client, 23 unheld need investigation. No publishing or changes to the underlying exports.

- Mortar Cannon (136909): 1.0.0 history specifies 50% less to place. In both clients `GrantedEffectsPerLevel.CostAmounts` for `MetaMortarCannonPlayer` is floor(wiki/2) at all 20 levels (9–60 vs 18–121), multiplier 100. `SupportMortarCannonPlayer` has a separate `meta_totem_support_mana_cost_+%_final` of −50 for supported skills. Do not double the placement cost or halve it again.
- Ruzhan's Gambit (136698) identifies `CommandFireDjinnFireRunesPlayer`, cast 400 ms, but its 1.0 s matches `FireRuneFireDjinn` (1000 ms). Kelari's Deception (132411): player 400 ms, `ExplosiveTeleportSandDjinn` 800 ms. The two **player** stat sets both give −50 rather than −70 for `movement_speed_+%_final_while_performing_action` in both clients. These are source values, not stopwatch measurements. Review which actor each field should describe.
- `review.descriptions.tsv` classifies visible changes, including 611 descriptions plus 7 presentation-only changes, 526 standard quality and 310 additional Gemling fields. 384 quality changes only replace decimal/integer lower bounds with zero (377 outside holds); another four change numbers without changing wording. Self Sacrifice (151155) says 0 seconds in quality but 4 seconds in the ordinary line; `self_sacrifice_energy_shield_recovery_duration_ms` is 4000 at level 1 in that article and both client drafts. Mana Tempest and Skeletal Cleric also change decimal precision; Blood Boil merits rounding review. A different line count is not proof of an extra gameplay effect.

For optional entity evidence use `--entities` in place of `--sources` on `gem_semantics PATCH ROOT NUMBERED_GEMS --entities PASSIVES MODS ITEMS`, then run the same catalogue command as above. Use separate draft prefixes per patch/run. `*.monsters.tsv` records direct `MonsterVarieties.GrantedEffects` (21,087 links including internal entries, 51 overlap graph targets across 27 effect IDs on 1.0.1.1); the overlay links through minion commands and carries primary and commanded cast times. Monster use does not promote availability. `*.uniques.txt` resolves `UniqueStashLayout.WordsKey` through `Words.Text`. `review.grants.tsv` records explicit `Granted as … from {{il|…}}` wiki claims, not client mod ownership. 97 of 127 claims match a client unique name (89 distinct names); absence is inconclusive. No area/spawn, named unique modifier ownership or obtainability inference.

Native inventory additions: `articles::test_review_evidence`, `articles::test_named_item_grants`, `semantic::test_command_timing_evidence`; no reclassification of Python tests.

Native measurements (warm, standalone, excludes compilation): earlier source-only semantic pass 1.12 s / 171,460 KiB on 1.0.1.1; optional entity pass 1.36 s / 182,200 KiB (1.0.0.5.3: 1.42 s / 179,648 KiB). Prior-aware catalogue replay before 0.64 s / 27,932 KiB, after 0.70–0.72 s / 27,420–27,560 KiB. Both semantic summaries matched earlier outputs byte-for-byte; nine catalogue files reproduced identically across two runs.

## Phase 3.26 — Wiki consistency, actor timing and source evidence

Use the Phase 3.25 commands with separate draft prefixes. No network or Python is needed for saved snapshots. `catalogue` now adds:

- `.internal.tsv`: article-only checks on **matched** articles. Compare the first summary section with a unique same-wording level 1/20 line (389/432 matching endpoints), and check 210 direct single positive percentage quality ranges against the article's permille operand (0 or 1 to 20 quality). Self Sacrifice 151155 is the sole flagged contradiction: quality says zero seconds while the ordinary line and 4000 ms level 1 stat agree. This targeted duration rule is not a general duration parser. Absent checks are not passes; no secondary section is compared to the primary progression. Preserve holds even when a check flags a difference.
- `.actors.tsv`: on 25 minion command links the wiki time matches the player alone 21 times, both actors three times, and the commanded effect alone once (Ruzhan’s Gambit). The source is cast metadata, not observed animation duration. Missing command evidence does not establish a match.
- `.descriptions.tsv` gains `evidence`. Among 142 number-only ordinary differences, 22 match the older client, 62 match both level 1 and a minimum tier with unchanged upper endpoints, 45 level lines and four upper endpoints have exact integer rounding ties (two of those four also change the start), seven others only change lower bounds, and two require secondary stat sets. Half-step evidence requires compatible same-level operands, not proof of the client's actual rounding convention. For the other 469 non-presentation differences, 80 match prior text and 11 are held; 378 still need effect/wording review. Seven presentation-only rows are separate.

Manual cross-check on both clients: Soulrend set 132 has `base_chaos_damage_to_deal_per_minute_if_target_has_decay` 60639 at the top end, or 1010.65/s (wiki 1010.6, draft 1010.7). Blade Vortex revision 155225 says 5–8 hits and 65% slower disintegration. Sets 991/992 give `blade_vortex_maximum_number_of_hits_per_blade` 6–8 then 7–9 over exported tiers; `blade_vortex_blade_hits_vs_normal_and_magic_monsters_use_+%_durability` changes from −65 to −85. Do not equate an old percentage with proof that the entire article matches the older client.

`--entities` adds `.locations.tsv` keyed by monster ID: direct WorldAreas references, positive-weight pack entries, pack bosses/additions and SpectreOverrides substitutions. Exclude `NULL` area sentinels. WorldAreas2 references tags, not areas. 1.0.1.1 contains 307 direct bosses, 2077 weighted, 736 boss and 1399 additional pack references, plus 209 Spectre substitutions. Includes developer areas; not spawn, capture or binding eligibility. `.named.tsv` gives 14 KeywordPopupItemReference examples through Words and BaseItemTypes, not unique mod ownership. No inference of companion eligibility, minion power or reservation.

Native inventory additions: `articles::test_internal_evidence`, `test_rounding_evidence`, `test_verified_tier`, `test_primary_and_quality` and `semantic::test_monster_links`. No Python cases reclassified. Prior-aware replay was 0.70–0.72 s / ~27 MiB, now 0.75–0.77 s / ~27 MiB warm; all eleven files reproduced byte-for-byte. The existing semantic summaries are unchanged on both clients.

## Phase 3.27 — Wiki ranges, editorial queue and Spectre pairs

[Manual of Style revision 140003](https://www.poe2wiki.net/index.php?oldid=140003) recommends updateable data, not a particular rounding rule. Use observed infobox conventions where the guide is silent. Show level 1 through the last visible level in ordinary summaries (including secondary sets); keep the actual `gem_min_level`, tier and per-level mechanics. Standard quality uses 1–20%, Advanced Thaumaturgy uses 0–20% as in the dedicated table. Scale only marked quality operands, not companions such as duration. Keep small per-point bonuses visible (e.g. 0.02 m), using up to five decimal places for optional precision. No global rounding-policy change: exact ties and recurring decimals remain review cases.

Replay the Phase 3.26 commands with regenerated drafts for **both** patches. The expanded semantic run emits `<gems>.groups.tsv` (draft, visible line, effect row / stat-set row and contributing stat IDs). Catalogue review reads it when present; identical wording with conflicting sources is ambiguous. `*.effects.tsv` reconciles visible lines as a multiset within headings first, then flags different operands, heading changes, or one-sided lines. A section change can be a renamed heading. A line without an identified group, a rewrap, or different wording is not evidence that a mechanic was removed. Source attribution is on the client side; wiki prose does not carry a guaranteed stat ID.

`*.queue.html` and `*.queue.tsv` are offline, review-only. Check the revision and the current value before editing. The fields are canonical snippets, not literal whitespace-sensitive patches. Preserve all unrelated markup. The HTML hides likely patch lag by default. A contradiction is stronger evidence than agreement between two exports of the same data. An actor match still needs an editorial decision. Historical holds and conflicting stat IDs are excluded. The queue intentionally covers only supported numeric changes, the zero-duration conflict and numeric summary changes matching the older draft. It is not a list of all discrepancies.

`--entities` also emits `<gems>.spectres.tsv`. Each row shows the two monster IDs, encountered area references, ordered `GrantedEffects` IDs @ raw cast milliseconds, skill-list comparison and changed raw columns. Compare attack and movement speed, life and damage multipliers, and six modifier reference lists. Modifier numbers are patch-local table rows and list order can differ. This is not a damage simulator, an eligibility test or a claim that the skill is usable by a raised Spectre.

Native inventory additions: `articles::test_effect_alignment`, `semantic::test_spectre_difference`, `semantic::test_spectre_skills`; extended quality and local skill fixtures. No historical Python tests reclassified.

On the saved 1,303-title replay (1,212 comparable), differences went from 7,468 to 7,016, with no new differing article/field pairs. Numeric and historical reports are byte-identical. The queue contains 116 proposals for 15 articles, excluding all 102 holds. Of 209 current Spectre substitutions, 165 have identical ordered skill lists, 3 differ only by order, and 41 have different multisets. All 14 catalogue files reproduced byte-for-byte. The same-input catalogue benchmark measured 0.78 s / 27 MiB before and 0.96 s / 28 MiB after; timings vary with system load.

Queue safety: `articles::test_queue_markup` covers raw numeric-only description changes and guards embedded links, nested templates and reference text. The 116 proposed current values each matched exactly one field line in the corresponding saved title and revision. Recheck the latest revision before making any change. Final warm replay with this guard: 0.72 s / 29 MiB vs 0.73 s / 27 MiB baseline; no material speed difference.

## Phase 3.28 — Named Spectre substitutions

Run `gem_semantics` with `--entities` as in Phase 3.26. Open `<gems>.spectres.html` offline or read `<gems>.spectre-changes.tsv`. The two filters intersect; clear the skill filter to see every name change. Each row follows `SpectreOverrides.Monster` → `Spectre`, retaining the exact MonsterVarieties IDs even when multiple sources share one target. Skills are granted-effect IDs with raw cast ms; subtract occurrences, not just unique IDs. Area names come from explicit WorldAreas references on the **encountered** record. Show each area row once; `.locations.tsv` retains all pack and boss edges. These are not verified spawns, eligibility, Spirit costs, or AI usage. Modifier references are patch-local.

1.0.1.1: 209 substitutions, 14 different display names, 125 with area references. 41 skill differences: 18 removal-only, 8 addition-only, 15 both. 1.0.0.5.3: 200 substitutions, 9 different names, 123 with area references and 39 skill differences. Warm before/after `--entities` on current client: 1.43/1.28 s and 178284/178656 KiB RSS; older client 1.49/1.30 s and 175484/175968 KiB. Indexed monster rows replace repeated scans of serialized area edges. All previous outputs byte-identical; repeat generation verified on both patches. Native inventory additions: `semantic::test_spectre_skill_delta` and `semantic::test_monster_areas`. No Python cases reclassified.

## Phase 3.29 — Stable relationship explorer and patch impact

From a clean checkout run `tools/ci/goose-patch.sh --explore OLD_PATCH OLD_ROOT NEW_PATCH NEW_ROOT`.
Without `--explore`, the script still runs `--sources` and skips graph construction.
To reuse two `gem_semantics --entities` outputs without reading clients again:

```sh
tools/goose build goose/bench/explore.goose --offline -o .cache/goose/explore-graph
.cache/goose/explore-graph 1.0.0.5.3 "$out/old.gem.facts.tsv" 1.0.1.1 "$out/new.gem.facts.tsv" "$out/graph"
```

Open `graph.html` offline. Search by name or typed game ID, follow references in either direction,
and use browser history to retrace a path. Current properties, links and reverse links are separate
from the change history. Removed IDs can still appear in that history. `graph.changes.tsv` counts
added/removed `(source, field, target or =literal)` occurrences, ignoring row and list order.
`graph.impact.tsv` gives one shortest predecessor per **additional** dependent per side, not all
paths. Removed facts propagate only through the old graph; additions only through the new graph.
A reference is not proof of mechanics, availability, stacking, or an article needing an edit.
Coverage is limited to exported facts: for example skill timing is CastTime, not all per-level data.
Renamed IDs appear as removals/additions. Numeric draft values and translated text can both change.

1.0.0.5.3 → 1.0.1.1: 54,561 → 54,872 IDs and 74,934 → 75,944 distinct labelled links;
529 changed sources and 54 additional dependents across both sides. Search `ReflectionPlayer`:
1,000 → 12,000 ms, linked to two modifiers and a gem whose base item is one more hop away.
Six monster modifier columns gave 4,300 occurrences of 235 IDs; 70 had translated draft text.
`Nothing` and `PinnacleAtlasBoss` had no exported details. No inferred stacking rules.

Warm native current entity run: 1.38 s / 175 MiB before, 1.65 s / 215 MiB with facts;
prior: 1.27 s / 168 MiB before, 1.64 s / 212 MiB after. Existing outputs matched byte-for-byte.
Two native comparisons took 0.33–0.43 s / 115–116 MiB, all three outputs identical.
Native-only coverage: `tools/goose-test verify goose/tests/graph.goose` (duplicate counts, ordering,
invalid input, impact, stat joins) and `goose/tests/semantic.goose`; no Python migration assignments.

## Phase 3.30 — Skill progression and article impact

`--explore` now extracts raw, level-keyed skill costs, timing, reservation,
crit, damage, stat sets (including secondary sets), quality and support type
constraints. Equal consecutive values are compressed; gaps break a run. Values
are raw DAT units, not wiki percentages. For example `BaseMultiplier` 6000
means `(10000 + 6000) / 100 = 160%`. `Mechanic` refers to `ActiveSkillType`;
`GemTag` is separate. Neither an allowed type nor a trigger flag establishes
actual compatibility. `Topic:Poison` is a curated starting point (three named
stat IDs), not an exhaustive mechanic or capability classifier.

To include editorial destinations, give the patch script a directory containing
only saved gem API batches and optionally a **separate** single-page MediaWiki
formatversion=2 snapshot of `Version X.Y.Z` (revision ID and main-slot content):

```sh
WIKI_SNAPSHOTS="$batches" VERSION_SNAPSHOT="$notes" \
  tools/ci/goose-patch.sh --explore "$old" "$old_root" "$new" "$new_root"
```

Or append `"$out/wiki.articles.tsv" "$notes"` to the Phase 3.29 `explore`
command, using the new `catalogue` identity file. No network access is required.
The current catalogue determines identity from metadata, variant, skill, class
and format, including unchanged articles. Its revision overlay is applied equally
to both graphs; it does not claim that a revision existed during the older patch.
`graph.articles.tsv` reports one predecessor path per side, preferring a changed
skill or stat set over a changed draft. It is not exhaustive. Holds remain in
that file, but not the browser's **Review articles** filter. The first matching
bullet is a case-sensitive title mention in the wiki copy, including hotfixes.
It neither verifies a number nor establishes that unmatched changes were undocumented.

Replayed 1.0.0.5.3 → 1.0.1.1 with 1,212 gem revisions and version revision
155351. 68,487 current IDs, 206,455 distinct relationships, 692 direct changes
and 546 additional dependents. Of 62 article paths, 59 reached a skill/stat set;
Cyclone was held (`is_in_game=false`), 31 other titles matched bullets, 30 did
not. Eight TrapThrowPlayer records added `UsableWhileMoving`; verify behaviour
in game. Fire Trap and Shadow Extraction both have separate damaging effects.

Warm current native extraction: 1.60 s / 215 MiB before, 1.98 s / 235 MiB after.
Expanded comparison and browser generation: 0.72–0.94 s / 230 MiB. Both existing
entity reports and all prior catalogue outputs matched byte-for-byte, as did old
snapshot deltas/impacts and two runs of the four new reports. Firefox rendered
the Fire Trap paths. Native-only tests: graph (9/56), semantic (13/69), articles
(46/406) cases/assertions in debug and compiled modes; no Python cases reassigned.

## Phase 3.31 — Repeated changes, support checks and numeric evidence

Use the Phase 3.30 `--explore` command. The new reports are offline and
read-only. Open `graph.html` in a browser; the overview links to groups and
mechanic topics. **Support changes** searches both ends of a changed pair.
Open a primary `Skill` (not a `Gem` draft) to see its current checks. Select
**Numeric note checks** for claims with linked subjects, or use the overview
for the full list, including unresolved subjects.

- `graph.patterns.tsv`: at least two distinct existing skills or stat sets share
  a type addition/removal or direction of numeric change. Type positions do not
  matter; active, minion and support-added roles are labelled separately.
  Curves require identical level coverage. A larger stored number is not
  necessarily a buff, and a group is not evidence that the notes omitted it.
- `graph.supports-old.tsv` / `graph.supports-new.tsv`: primary effect IDs,
  not article titles. Read numbered allowed/excluded rules as postfix AND,
  OR and NOT, with unjoined alternatives ORed. `P` passes base types only;
  `N` lacks the required types, `X` matches an exclusion, `B` cannot be
  supported, `S` has a no-sockets marker. `M` needs minion context, `W` a
  weapon check, `Q` quality context, `?` missing/invalid evidence (including
  sparse or over-32-token rules). This doesn't simulate secondary effects,
  supports changing other skills' types, actual equipment or gameplay benefit.
- `graph.supports.tsv`: changed checks for pairs present on **both** axes in
  both patches. `graph.supports-roster.tsv`: passing pairs where a primary
  skill or support is present on only one side. Absence isn't a failed rule.
- `graph.claims.tsv`: requires the optional saved article and version inputs.
  A narrow grammar checks attack-damage endpoints, a channelled movement
  penalty and removal of a support cost multiplier. Resolve article → exact
  variant → named effect and role before reading the property. Ambiguous,
  missing or different identities do not get a verdict. Approximate crossbow
  reductions are level-20 samples only. Other wording is not audited. The
  saved version page is the wiki's copy, not an independent official source.
- `goose/data/mechanic-topics.tsv`: one exact stat or type ID per row; only
  IDs present in that client get links. The 22 topic pages show related
  changed records, including modifiers and exclusions, not an exhaustive
  list of skills that can cause a mechanic.

### Replay: 1.0.0.5.3 → 1.0.1.1, wiki revision 155351

95 topic links per client, 68,508 current IDs and 206,547 links. 22 groups
across 74 distinct records. All eight trap throws gained `UsableWhileMoving`;
Weaver's Trap gained it as an added type. Each throw already had
`can_perform_skill_while_moving` and a −70% movement modifier on both builds.
Test Mobility and Deliberation first, rather than inferring a movement buff.

636 primary skills × 698 then 700 supports. All 157 changed checks went
from `N` to `P`: 16 for trap throws and 141 for Heart of Ice after gaining
`Hit`. The notes describe a Heart of Ice damage-support fix, not a guarantee
that each pairing is useful. Toxic Residue (7) and Scattered Fragments (4)
add 11 separate passing pairs. Detonate gained `Spell` but has no sockets.
Six exact checks matched across Fire Trap, Shadow Extraction's Backstab,
Blade Vortex and Streamlined Rounds. All six crossbow samples were lower.

Native `measure.c`, median time and maximum peak RSS of three paired runs,
with the same article order: current entity extraction 1.995 → 2.019 s
(237 → 237 MiB), previous extraction 1.956 → 1.981 s (235 → 234 MiB),
comparison and HTML generation 1.077 → 1.087 s (230 → 233 MiB). These are
local measurements, not a speedup claim. All non-topic facts and the existing
change, impact and article reports matched byte-for-byte for the same inputs.
The full offline wrapper completed through the original nine files; the final
explorer was replayed on those raw outputs after adding the separate roster.
All ten files reproduced. Different shell glob orders affected article order,
not revision identities or paths (`LC_ALL=C` in the wrapper). Without wiki
inputs, article and claim TSVs were header-only; group and support reports
were unchanged. Firefox displayed the overview, Fire Trap checks, movement
topic and Toxic Residue's seven candidate pairings.

Native-only inventory: `goose/tests/patterns.goose` (9 cases / 59 assertions)
covers series validation, membership vs. ordering, postfix gates, matrix and
roster alignment, claim grammar, ambiguity, discrepancies and topic IDs.
`tools/goose-test verify-many goose/tests/{patterns,graph,semantic,articles}.goose`
passed 77 cases and 590 assertions per backend. No Python cases reclassified.

## Phase 3.32 — Wiki evidence and support validation

`tools/ci/goose-patch.sh --explore` writes `graph.html` and the TSVs below.
Use `WIKI_SNAPSHOTS` for saved gem pages and optionally `VERSION_SNAPSHOT`
for the release article. This is a read-only comparison, never a wiki edit.

- `wiki.prose` captures narrow, literal statements after the Item template,
  with line, revision, exact variant and hold. `graph.editor` checks selected
  lead names, commands, cooldowns, level damage, weapons and support claims.
  `graph.review` filters out holds and unresolved statements. Unknown wording
  isn't verified. A support type like Hit is not proof of gameplay behaviour.
- `graph.contexts` and `graph.context-changes` supplement the primary matrix.
  Never combine two effects to satisfy a conjunction. 926 effects and 50
  minion contexts × 700 supports: 193 newly passing checks, 30 newly excluded
  (15 each for Azmerian Swarms and Ravenous Swarm). Not 223 confirmed
  gameplay changes. `graph.client-{old,new}` checks SkillGemSupports separately;
  the client list does not feed the predictor. An incomplete list cannot
  establish removal. The wiki may reproduce the client's suggestions.
- Copy `graph.playtest.tsv` elsewhere and set `SUPPORT_OBSERVATIONS` to the
  filled TSV. Preserve patch and exact IDs; source `gem`, `item` or `passive`,
  optional weapon class, quality type additions `on`/`off` or unknown (blank),
  optional single eligible linked support, observed `pass`/`fail` and evidence.
  `graph.observations` compares predictions with and without that link. No
  playtests supplied. The schema exposes type additions and exclusions, not
  arbitrary type removal or runtime conditions. No guessed removals.
- `graph.integrity`: 44 movement penalty leads, two supports with no passing
  base actor (both have unresolved minions), 30 secondary change paths to
  24 articles lacking a matching version row. This doesn't prove the page
  wasn't edited. No new spell minimum damage without its type or retained
  quality stat losing a previously shared dependency triggered these checks.

1.0.0.5.3 → 1.0.1.1: 1,212 revisions, 7,407 statements, 135 held. The
26 findings on 23 articles include 16 lead differences, one command and nine
recommendations. Azmerian Swarms revision 150267 lines 168, 173 and 174
still list Meat Shield I, Feeding Frenzy I and Meat Shield II. All three
were removed from the client list and now explicitly excluded. The other
six recommendations are still listed: investigate the model first. Current
client: 7,237 consistent, 255 unresolved, seven disagreements out of 7,499.

Native-only inventory: `goose/tests/evidence.goose` (11 cases, 84 assertions)
adds prose boundaries, holds, command targeting, context and minion gates,
playtest validation, five integrity rules and suggestion reconciliation.
No Python cases reclassified. Three paired native runs (median wall time,
maximum RSS): catalogue 0.816 → 0.842 s, 29 → 30 MiB; explorer 1.180 →
1.579 s, 233 → 246 MiB. All 32 graph and catalogue files checked reproduced
byte-for-byte. Existing graph TSVs and catalogue TSVs matched the baseline;
replaying the blank playtest sheet produced identical results.

## Phase 3.33 — Bounded native indexes and report generation

Optimize the implementation, not the evidence rules. The fact loader links
unique occurrences as it interns rows and retains the original multiset;
graph validation replays both head indexes in edge order. Support rules are
validated once and evaluated with a bit stack or direct alternative lookup;
weapon restrictions are indexed per column. Article, variant and source
joins use narrow indexes; encounter areas use report-local dense stamps.
Scalar byte diagnostics count the actual wire bytes, not normalized booleans.
The HTML exporter escapes spans and writes bounded chunks rather than
retaining a second full report in memory.

Offline synthetic measurements, compiled v2026.6, starting revision
`751041a2`, on the same cloud host (not the installed client):

| Workload | Before / after median (ms) | Scope |
|---|---:|---|
| Explorer, 70,842/70,846 entities, 205,773/205,781 links, 1,212 articles, 7,272 statement rows | 596.50 / 511.82 | Entire explorer, nine alternating pairs after warm-up |
| Catalogue, 1,303 titles, 1,418 drafts | 559.84 / 257.83 | Entire catalogue, after earlier editor optimization, nine pairs |
| Fact ingestion, 263,001 records | 130.19 / 97.22 | Load only, 12 pairs |
| Graph validation, 768k nodes, 3.072M edges | 127.36 / 27.09 | Validation only, five runs of 24 checks |
| Support contexts, 976 actors × 700 supports | 528.83 / 203.16 | 20 builds per process, nine pairs |
| Primary matrix, 636 × 700 | 116.55 / 89.35 | 20 builds per process, nine pairs |
| Editor evidence, 1,212 revisions and 7,407 statements | 37.47 / 16.90 | Component, 10 paired runs |
| Encounter area index, 204,800 edges | 79.75 / 9.18 | Ingestion and label traversal, 17 pairs |
| Raw profiler, 105,000 PoE 1 fixture rows | 272.00 / 149.50 | Whole graph command, 12 pairs |
| Raw profiler, 205,000 mixed PoE 2 fixture rows | 373.20 / 331.50 | Whole graph command, 12 pairs |

Explorer fixture: 66,000 generic nodes with three labelled edges each,
636 primary effects, 290 additional effects, 50 minion contexts, 698/700
supports with postfix rules, and a synthetic article/prose overlay. The
median process peak RSS was 121,236 / 101,544 KiB; all 17 outputs totalled
25,479,040 bytes and were byte-identical across all runs. Timing varies on
the shared host. Do not combine component ratios or extrapolate to the
pinned full game exports. In the large graph-validation test the temporary
replay increased RSS 6,016 KiB, proportional to eight bytes per node.
Catalogue RSS grew from 14,880 to 15,528 KiB (maximum); all 16 outputs matched.
The raw profiler preserved all 230,000 individually emitted mixed-fixture
edges and diagnostic reports except timings. The shared-codec prototype was
rejected after ablation; it is not part of this phase.

Native-only coverage: `editor_index`, `catalogue_index` and `support_gates`
(new suites) plus cases in `graph`, `semantic`, `patch_report`, `profiling`.
The inventory is 68 native suite files and 350 `test_` functions, from
65 and 343 respectively; no Python cases reclassified. Exact installed-game
end-to-end parity and performance remain to be rerun.

## Phase 3.34 — Compact snapshots, bounded directory decoding and memory reuse

Replace general-purpose graph fact dictionaries with collision-checked
compact slots containing a dense row ID and a hash tag. The original bytes
remain the identity; hash tags are only a rejection shortcut. Counts are
stored by row. Record predecessor IDs directly during BFS, retaining only
live queues; article paths no longer serialize and reparse a second traversal.
The explorer borrows the same article overlay for both snapshots and keeps
report ranges in one append-only arena, releases completed phases, and trims
unused data-stack pages before rendering. Dense type domains and compact
support result rows avoid graph-sized maps and duplicate actor computations.
Source drafts are parsed through reusable fields and entity labels replace
retained large DAT buffers. The raw directory scanner walks both compression
layers through reusable pages; its visit budget preserves arbitrary descriptor
order by falling back to materializing only the inner payload when necessary.
The profiler counts and validates excluded paths but does not retain them.

Paired synthetic measurements against `238c0bd8`, native v2026.6:

| Workload | Median wall ms (before / after) | Median peak RSS KiB |
|---|---:|---:|
| Repeated-profile explorer, 70,842/70,846 nodes, 205,773/205,781 links | 527.59 / 347.59 | 101,540 / 66,152 |
| Diverse-profile explorer, 70,939/70,943 nodes, 210,600/210,610 links | 480.99 / 345.21 | 102,440 / 68,966 |
| Doubled diverse explorer, 136,939/136,943 nodes, 408,600/408,610 links | 1436.42 / 740.65 | 195,112 / 127,440 |
| Raw profiler, 111.8 MB nested index and 205k rows / 230k graph edges (worker paired benchmark) | 600.90 / 383.60 | 208,064 / 32,940 |
| Raw directory index only, 1,272,005 file records (worker paired benchmark) | 311.40 / 107.60 | 194,006 / 13,568 |
| Schema-valid entity extraction, 12,500 monsters / 42,000 mods / 9,000 effects | 134.97 / 102.47 | 65,516 / 52,460 (maximum) |
| Numbered source extraction, 30k mods / 6,500 items / 9,582 passives (process CPU ms) | 236.62 / 158.03 | 41,088 / 36,736 (maximum) |

Explorer comparisons use nine alternating pairs after warm-up, one pinned
CPU, and exact file hashes. The diverse retest used 12 randomized-order pairs
with a short pause and a different CPU; the initial pair series was noisy and
did not establish a time win. Final integrated raw rerun gave 742.00 / 727.09 ms
and 208,060 / 32,968 KiB, so the strong peak reduction is reproduced while
latency varies substantially. These are fixture measurements rather than
installed-client results. All 17 explorer files matched on all three scales;
raw graph, references, impact, recover, payload and suggest reports matched
apart from timings, including all 230,000 individually emitted links. The
historical investigation command failed identically with the same-build input
on both sides, not a passing investigation run. Nine entity and three source
report streams also matched byte-for-byte in their focused tests.

Component-only observations: the compact index reduced the full repeated
fixture from 488.13 to 358.63 ms and RSS 101,544 to 81,194 KiB; direct path
arrays further reduced the compact-only peak from 81,240 to 71,186 KiB.
Repeated actor profiles store only 44,800/445,200 primary and 71,400/683,200
context result bytes; diverse profiles retain 426,300/445,200 and
655,200/683,200. Diverse matrix timings were only 2.5–4% faster in longer
paired trials, not a universal dedup speedup. Contiguous raw-relation summary
runs are roughly 8% faster ordered and 7.8× faster shuffled on a 3.072M-edge
fixture. Reusable BFS frontiers reduce RSS by about 3.9 MiB on a million-node
chain. Narrow edge layout, CSR and bitpacked visitation trials were rejected
because of weaker throughput or insufficient whole-program benefit. Goose
uses virtual data-stack reservations; instrumented allocation count decreased
from 77 to 66 mmap calls in the final integrated explorer (62 before
adding the compact support-domain machinery), but the huge reserved virtual
sizes are not physical allocation measurements. Do not equate
these counts with per-record heap allocation or add component speedups.

Native-only inventory: 70 suite files and 360 test functions (was 68/350),
including new `source_stream` and `entity_labels` suites. Existing cases
cover malformed and colliding borrowed keys, overlays, path order, dense
mechanic domains above 128, exact source rows and overlapping/corrupt nested
archive descriptors. No Python cases reclassified; the installed-game
end-to-end benchmark remains pending.

## Phase 3.35 — Offline wiki-maintainer graph, wave 1

The separate native `goose/bench/maintainer.goose` command indexes pinned
MediaWiki snapshots and their source evidence, retrieves bounded neighboring
facts, and plans review-only candidates from two game snapshots. See
[the maintainer guide](../guides/maintainer.md). It neither renders wiki code
nor publishes. An explicit source identity/dependency is evidence of the
saved source, not a proof of runtime behavior or an instruction to edit.
Missing/ambiguous identities, dynamic sources, stale revision provenance, and
traversal limits remain visible. Game facts and wiki facts stay distinct.

Exact native gate on `7d394ef`: 75 native suite files / 397 test functions
(was 70 / 360). The five new suites passed 74 debug/native executions and
4,224 assertions; the existing snapshot compatibility case additionally
passed on both backends (20 assertions). The offline CLI acceptance exercised
30 distinct synthetic facts/citations, provenance conflicts, game-origin
boundary checks, known custom namespaces, and malformed/incomplete inputs.

A read-only sample of ten actual PoE2Wiki revisions (Fireball, modules,
templates, and site CSS/JS) yielded 2,100 fact occurrences and citations /
1,054 distinct triples: 119 direct, 1,947 candidate, 34 unresolved. Nine
exact-output native index reruns gave median 23.980 ms and 7,748 KiB peak RSS.
Fireball's explicit item/skill dependencies survived; the absent explicit
gem variant stayed unresolved. A synthetic cast-ms change gave two
side-specific Fireball review candidates, not an observed live-game patch.

Worker synthetic timing for the new planner (pre-final provenance hardening,
no prior implementation baseline): both 278,764/278,778-row game
snapshots (~9.81 MB each, ~70.9k entities and 210.6k links) plus 4,308 wiki
overlay facts and citations produced a 300,559-byte report with 333 removed
and 347 added occurrences and 350 Page/Cargo entity-side candidates. Five
fresh runs had median 382.55 ms elapsed (312–625 ms under concurrent-worker
load) and 60,048 KiB peak RSS.

Worker retrieval provenance hardening on 273,877 game rows plus 3,636
wiki facts and matching citations measured median 131.47 / 157.47 ms and
32,896 / 33,920 KiB (before / after hardening). Doubling the game input to
542,778 rows measured 280.69 / 324.89 ms and 63,744 / 65,920 KiB. These
grouped concurrent-worker timings are indicative only, comparing revisions
of the new retriever rather than a prior product. Hardening rejects wiki-only
IDs in game inputs and distinguishes internally verified revision provenance
from missing or conflicting evidence.

The sample is not a full-wiki crawl, an installed-client parity benchmark,
or an evaluation of LLM answer quality. Lexical extraction and bounded
retrieval omit unknown/dynamic behavior; CSS relationships are candidates,
not a resolved cascade. No SOTA or comprehensive coverage claim. No Python
cases reclassified.

## Phase 3.36 — Intent-aware retrieval and verified source context, wave 2

The maintainer command now distinguishes template arguments/function calls,
scope-safe Cargo and Lua definitions, semantic wiki fact changes, and
game-side relationship recipient reviews. It can pack bounded ranked facts
and exact saved-revision source excerpts into a data envelope.
A context claim must be reproduced by the shared source extractor; a
matching revision/line alone cannot certify a fabricated triple. Original
and effective confidence remain separate and excerpts are untrusted data.
No live rendering, wiki mutation, or automatic publishing is involved.

Exact gate on `ca51373`: 76 native suite files / 424 test functions
(was 75 / 397); 128 new-suite debug/native runs and 6,234 assertions passed,
plus the existing compatibility case on both backends (20 assertions).
CLI acceptance passed 44 distinct synthetic facts/citations and provenance,
source substitution, mixed revisions, metadata, change witnesses and limit
checks. No Python cases reclassified.

The same ten pinned real wiki revisions yielded 2,444 occurrences/citations
and 1,348 distinct triples (378 direct, 2,031 candidate, 35 unresolved).
Nine paired native index runs: 23.057 / 30.706 ms elapsed and 18.268 /
26.108 ms process CPU from wave 1 to wave 2; 7,720 KiB median peak RSS
unchanged. This is increased coverage with measured additional work, not an
indexing speedup.

The fixed evaluation corpus has 12 disclosed development and seven
independently reserved held-out questions, split between the real sample
and synthetic sources. Gold includes exact fact/source revision/line
coordinates. Plain candidate and explicit-intent candidate initially use
the same wave-1 indexed corpus; pipeline mode also uses the candidate
extractors. Seven alternating fresh-process samples per question/mode,
CPU-pinned, with deterministic outputs:

| Question set | Wave 1 proofs | Wave 2 plain | Wave 2 intent | Wave 2 pipeline |
| --- | ---: | ---: | ---: | ---: |
| Real development | 10/21 | 21/21 | 21/21 | 21/21 |
| Real held-out | 6/11 | 11/11 | 11/11 | 11/11 |
| Synthetic development | 10/15 | 13/15 | 15/15 | 15/15 |
| Synthetic held-out | 10/10 | 10/10 | 10/10 | 10/10 |
| Total | 36/57 | 55/57 | 57/57 | 57/57 |

All 57 gold proofs were available in the final candidate corpus. Mean
gold precision lower bounds (unjudged facts penalized, not exhaustive
relevance judgments) were .374 / .468 / .492 / .486 across the four modes.
Synthetic held-out precision decreased .652 to .577 for intent and .550
for pipeline despite equal proof recall. All 120 returned rows per mode
were corpus-connected, with zero disconnected returned paths or unsupported
citations. Median of per-question process medians was 3.309 / 3.688 /
3.152 / 3.328 ms, and median peak RSS 1,180 / 1,444 / 1,444 / 1,444 KiB.
These small-corpus, fresh-process measurements include startup and input
reading; concurrent-worker effects limit latency comparisons.

The pipeline's context validation reproduced verified source slices for
26/55 wiki gold proofs at a 2 KiB budget (25 passages) and 55/55 at 8 KiB
(61 passages), including byte equality to the corresponding saved ranges.
Worker example complete JSON envelopes, versus the same fact rows and
full cited pages, were Fireball 26,319 to 14,365 bytes (45.4% smaller)
and Cargo 68,208 to 17,317 bytes (74.6% smaller); these are bounded excerpt
reduction measurements, not lossless source compression or a speed claim.

Worker planner benchmark, same ~9.81 MB old/new synthetic game snapshots
and 4,308 wiki facts/evidence as wave 1: unchanged 350 review candidates,
411.33 / 438.09 ms median and 60,200 / 60,324 KiB peak. Adding 250 explicitly
removed and 250 explicitly added grants to unchanged skills yielded 350 /
811 review candidates (461 additional deduplicated recipient-side reviews),
412.33 / 451.81 ms and 60,452 / 60,712 KiB peak on seven interleaved pinned
runs. These are synthetic dependency reviews, not confirmed needed edits.

See `tools/ci/goose-maintainer-eval.sh` for reproduction with saved baseline
and candidate binaries. No full-client parity, whole-wiki relevance,
generated-answer quality or SOTA claim is established by this evaluation.

### Wave 3: reusable retrieval, corpus identity, parser observations and review paths

Exact integrated gate on `587f4a4`: 79 native suite files / 451 test functions
(was 76 / 424), including 91 maintainer functions. All nine maintainer
suites passed both debug/native backends: 182 runs and 7,314 assertions;
the existing snapshot compatibility case passed twice (20 assertions).
CLI acceptance passed all 44 distinct synthetic facts/citations and their
provenance checks, exact batch results and independent failures, prose byte
ranges and stale hints, corpus digest and scope checks, and capture digest
validation. No Python cases reclassified.

The same 19 development/held-out questions retain byte-identical Wave 2
default retrieval TSVs in all 19 cases, and real and synthetic fact/evidence
indices are also byte-identical. Independent five-repeat pinned evaluation
reproduced the Wave 1 to Wave 3 results of 36/57 to 55/57 exact proofs with
plain queries and 57/57 with explicit intent or the full pipeline. The
2 KiB/8 KiB source-context proof counts remain 26/55 and 55/55. All earlier
gold precision and sample-coverage caveats still apply.

Fresh-process native comparison of 32 identical queries (16 exact synthetic
IDs, eight lexical queries, eight code/Cargo/game/unknown/mixed queries):
273,865 synthetic game fact rows plus the ten pinned real wiki revisions'
2,444 fact/evidence occurrences. Five alternating CPU-pinned pairs after a
warmup: 5,556.525 to 192.792 ms aggregate measured elapsed time (28.82×),
5,663.776 to 195.575 ms driver elapsed time, and 35,716 to 35,692 KiB median
maximum per-process peak RSS. All 432 returned TSV rows, including empty
results, matched the one-shot query bytes in every repeat. Shared validation,
graph construction and input loading run once instead of 32 times; this is
a batch throughput measurement, not an individual query speedup. Compilation
and other lanes were active; memory is per-process peak, not a sum.

The corpus manifest binds ten exact saved page identities and content
digests to the captured response, and an exact repeat produced zero delta
rows. No inventory was supplied, so no complete namespace was claimed.
The worker's separate 20,000-page synthetic corpus benchmark reused exact
batch metadata in 38.501 ms compared with 82.656 ms fresh processing.
An independently supplied inventory can establish absence from one declared
scope, not chronological direction, global deletion, or live authenticity.

Captured real Fireball parse response (page ID 6214/revision 150406, response
SHA-256 `649684c5b3d17a8468aaa7423754b26038c4a3aa9a3fd3e62e790edfcdd0d7b4`)
had 191 observed dependency rows: 133 links, 49 templates, eight categories
and one ResourceLoader module. Twenty-two also occur in static extraction;
169 are observed-only. The response warned, so all six provided property
sets have positive-only coverage; the page revision does not pin the
revisions of transcluded pages. Neither observed-only nor absent-from-scope
implies a confirmed static scanner failure or a needed edit.

Prose retrieval adds BM25-style lexical scoring and a bounded graph ranking
hint for a matching saved revision. Six synthetic fixed questions (including
an absent-mechanic negative) and two real Fireball questions matched their
exact reference source ranges at both 2 KiB and 8 KiB, with and without
graph hints. All returned byte offsets matched the decoded original source;
the two real questions share one line of one article. This is coverage of
hand-labeled examples, not evidence that graph hints improve general search
quality. Untrusted excerpts remain lexical candidates.

Acquisition review now follows bounded typed, side-specific relationship
chains even when a changed acquisition object is upstream of an unchanged
item or skill. Wiki-change review detects surviving references to removed
declarations, with explicit missing/uncertain owner coverage, bounded
candidate counts, and review-only dispositions. Static paths cannot prove a
rendering failure or authorize changes; a removed declaration is not
necessarily a removed live symbol. Worker comparison on the prior synthetic
patch workload: 350 candidates unchanged, 337.47 to 341.94 ms median and
60,316 KiB peak RSS unchanged. Adding 125 old/new item implicit and 125
old/new recipe reward changes through unchanged support chains yielded
350 to 810 candidates (460 added deduplicated review recipients),
371.35 to 411.69 ms and 60,576 to 60,964 KiB (six interleaved samples).
For 1,000 exported functions and 1,000 unchanged synthetic callers with
300 omitted functions at a changed owner revision (3,001/2,701 old/new
facts and corresponding revision evidence), all 300 current callers were
recovered in the surviving-reference section with zero withheld alongside
601 unchanged ordinary candidates. Nine interleaved samples: 8.7825 to
9.6362 ms median, 3,752 to 4,016 KiB peak. These are synthetic review
coverage improvements, not proof of actual change impact.

Reproduce with `tools/ci/goose-maintainer.sh`,
`tools/ci/goose-maintainer-eval.sh`, `tools/ci/goose-maintainer-batch-bench.sh`
and `tools/ci/goose-maintainer-prose-eval.sh`. Exact installed-client parity,
whole-wiki coverage, generated-answer quality, and SOTA performance are
not established. No wiki mutation or data publishing occurred.
