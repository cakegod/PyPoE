# Game data integrity and relationship discovery

Goal: make every exported value traceable to a build, table, row and column (plus list position), test interpretations against the entire available dataset, and surface uncertainty **before** generating wiki updates. Python can do this too. Compact native records and checked readers make repeated exhaustive passes practical without retaining a Python object graph. Measure the actual cost rather than extrapolating from one table.

## Evidence, not just successful lookups

Keep declarations separate from observations. A declared link can pass binary and range checks but still point at the wrong table. Distinguish validated constraints, independently supported interpretations, inferred candidates, ambiguity, contradictory evidence and unresolved inputs. Missing data is not an invalid reference. Never promote an inference into an exporter automatically. Preserve counterexamples and the schema version behind each result.

Validate in layers: record width, pointers, lists and UTF-16; then nulls, enums and uniqueness where declared; then foreign keys and asset coverage; then domain rules such as translation arguments and parallel arrays. Finally compare across builds. When target rows move, match stable identities on both sides and test whether source references track those moves. Unchanged row numbers alone provide little evidence. Distinguish exceptions and unused client data from violations; the client cannot establish server-side behavior.

## Phase 1: offline developer profiler

Follow the [native setup](../../README.md#build-the-experimental-native-cli-linux-x86-64) first (including the codec sources). Run against an unchanged local root, not a cache being updated. No Python or network is needed for the scan.

```bash
out=.cache/goose/integrity
mkdir -p "$out"
tools/goose build goose/bench/dat_profile.goose --offline -o "$out/profile"
"$out/profile" 1 3.30.0.9.2 .cache/pypoe/3.30.0.9.2 > "$out/1.tsv"
"$out/profile" 2 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 > "$out/2.tsv"
awk -F '\t' '$1=="summary" || ($1=="column" && ($11 || $13))' "$out/1.tsv"
tools/goose-test verify goose/profiling/tests/profiling.test.goose
```

This is a research tool, not a pass/fail export gate. The first pass opens English/default candidates using normal source precedence, collecting row bounds without retaining decoded tables. The second reopens each successful table, checks its layout and count again, and profiles one physical column at a time. This does **not** fingerprint the bytes between passes. `build` identifies the requested game, patch and layout digest, not a verified content snapshot. Manifest/folder build conflicts are rejected.

Read the tab-separated records by first field. Require successful exit and a final `end` record (opened tables, catalog size); findings do not themselves fail the process.

- `uncatalogued`: DAT path from the bundle directory outside the candidate set, byte size, candidate rows and stride. -1 size means unreadable; -1 rows/stride means no plausible first marker; 0/0 is an empty header. Counts paths, not distinct tables. Not a recursive inventory of loose, localized, hidden or hash-only files. Some files use other formats.
- `table`: name, status (`ok`, `missing`, `unreadable`, `bad_layout`), selected path, rows (-1 if unavailable). Missing means no candidate found, not necessarily a missing bundle or an error in the game.
- `column`: table, name, encoding, link status, target, non-null values, nulls, distinct non-null values, empty lists, malformed reads, checked references, unmatched references, first unmatched row, element, integer value (-1 for text), target row count. Appended: target key name, offset, maximum frequency of one value, integer min/max, zero count, minus-one count, empty string count, count of 32-bit integers whose bits encode normal float32 values. Integer statistics exclude floats and strings; ignore zero placeholders for inapplicable or empty ranges. Distinct = 1 means constant among non-nulls. Locations are zero-based, scalar element 0; -1 denotes absent location/bound. The invalid count disambiguates a raw -1 value. Lists count individual elements. Distinct keys use validated UTF-16 content, the first reference word or the scalar bytes (floats are bitwise). Null markers follow the existing reader. A broken list counts one malformed read, not an invented number of elements.
- `row` and `offset` check the raw integer minus the declared origin against row bounds. `named` looks up exact text or integer keys, including empty strings. Named targets are reopened on demand; missing, malformed or non-unique target indexes are `unavailable`, not a set of invalid links. `unbound` means reference encoding without a target. `none` has no link. In-range does not establish semantic correctness.
- `summary`: label/value pairs over opened tables. `unknown` is the literal `Unknown` prefix, not every uncertain meaning. `cells` counts row × column slots, `elements` includes readable null list elements, `declared` counts columns with a target. Distinct counts remain per column, not global.

## Query the game graph

Use the offline `profile` binary above. These commands do not read wiki data.

```bash
kg() { "$out/profile" 2 1.0.1.2.2 .cache/pypoe2/1.0.1.2.2 kg "$@"; }
kg inspect Stat:fire_damage_+%
kg sources ItemClass:Wand
kg explain Passive:attributes2 Stats
kg path Passive:attributes2 Stat:display_passive_attribute_text
kg impact Stat:fire_damage_+% 2
kg via Pack:dev_pack MonsterPackEntries.dat
kg route Passive:attributes2 Passive:attributes1
kg candidates Item:Metadata/Items/Weapons/OneHandWeapons/Wands/FourWand1 80
kg assets Passive:attributes2
kg compare Stat:fire_damage_+% 1 3.30.0.9.2 .cache/pypoe/3.30.0.9.2
```

Use `TABLE.dat:Id` or `TABLE.dat:#ROW` for any opened table. `via` shows the full rows referencing the entity through a selected table, e.g. `QuestRewards.dat` or `CraftingBenchOptions.dat`. `path` follows declared references forward; `impact` follows them backward. `route` counts passive tree edges, not allocation costs. `assets` probes literal client paths, not inferred filenames. `candidates` tests domain, level and first matching spawn weight for base, inherited and default tags. It does not simulate crafting, existing affixes, special pools or server odds.

`kg history ENTITY PATCH ROOT ...` takes later builds in ascending order. Like `compare`, it reports independent observations for the same ID, not proven equivalence, renames or removals. Never compare raw row numbers across builds.

`kg coverage` reports table availability and per-column values, nulls, matched references, unmatched references, malformed reads, first unmatched row/element and unmatched empty strings. `kg unresolved` restricts this to missing inputs and problematic or unbound fields. A validated edge proves a lookup, not gameplay behaviour.

For explorer triples, retain the evidence stream and extract only after successful completion:

```bash
kg facts > "$out/evidence.tsv" &&
tail -1 "$out/evidence.tsv" | grep -q '^end[[:space:]]' &&
awk -F '\t' '$1=="fact" {print $2 "\t" $3 "\t" $4}' "$out/evidence.tsv" > "$out/facts.tsv"
```

`facts` requires nonempty, unambiguous IDs. `snapshot` also includes anonymous endpoints scoped to game and patch; use it for **one build only**. `identity` maps kinds to client files and reports keyed row counts. `fact` appends evidence type, source row, column, list element and target row to each triple. Literal properties are selected DAT cells encoded as JSON, not calculated mechanics. `projection` counts properties, emitted references and omitted references. Keep the build and layout header with the evidence.

## Research queries

Use the same `kg` helper. Results are hypotheses or observations, never exporter rules.

```bash
kg mine GrantedEffectsPerLevel.dat GrantedEffect
kg motifs BaseItemTypes.dat Stats.dat
kg proof Item:Metadata/Items/Rings/RingDemigods1 Stats.dat Modifier:AllAttributesImplicitDemigodRing1
kg rank Stat:fire_damage_+% Mods.dat
kg align Mods.dat 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3
kg replay Stat:fire_damage_+% 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 15 20
```

- `mine` compares a field with every other field, using list lengths and excluding missing values pairwise. After column index/name and feature type: paired rows, distinct left/right/pairs, complete composite key candidate, right entropy, mutual information, BIC gain in bits, first two rows contradicting each dependency direction (`-1` if none). A unique determinant trivially predicts anything. Prefer repeatable gains on held-out builds.
- `motifs` counts typed two-edge paths, distinct source rows, and a first example and gap. `proof` lists each supporting edge pair and counts paths before and after optionally withdrawing one intermediate row. Paths are not independent observations or proof of gameplay.
- `rank` returns up to 20 related records by personalized PageRank divided by occurrence degree. The walk follows both directions and restarts at the seed. Scores are not confidence estimates.
- `route` marks interior nodes unavoidable even by longer detours within that tree. `history` appends observed intervals for scalar/list properties and independently keyed references; a gap breaks the interval. Require `series_end`.
- `align` hides source IDs, excludes self-table links and matches unique outgoing signatures. `shape_summary` gives table, old/new rows, predictions, predictions with comparable IDs, agreements and abstentions. Review disagreements; do not infer a rename automatically.
- `replay` shows old rule/old input, old rule/new input, new rule/old input and new rule/new input. Supply nonzero signed 32-bit test values. Only direct, unambiguous single-stat English rules are evaluated; this is not a full article replay.

For temporal recovery use `profile GAME PATCH ROOT suggest OLD_PATCH OLD_ROOT`. `control` checks distinct unchanged ordinals against the predicted destination: stationary, moved, unknown, first mismatch and expected ordinal. It does not change predictions. The separate `explore` tool writes `.priorities.tsv` beside the full playtest plan; gain counts newly covered skills, supports and actor-specific transition types.

## Offline reasoning experiments

Build `tools/goose build goose/bench/reason.goose --offline -O2 -o .cache/goose/reason`. Use three-column `kg facts` triples as above. For anonymous junction rows use `kg snapshot` from **one build only**. Keep the evidence file; the exported triple joins back to its source occurrences. No predictions enter the exporters.

```bash
printf '%s\n' 'grant ?i ?s Implicit_Mods ?i ?m Stat1 ?m ?s' > "$out/rules"
.cache/goose/reason infer "$out/facts.tsv" "$out/rules" > "$out/proofs.tsv"
```

Rules are positive binary Datalog, one whitespace-separated head then one or more body triples per line, **predicate first**. Variables are `?a` through `?z`; head variables must occur in the body. Constants are single tokens. The example follows the first modifier stat only. Joins can bind intermediate rows, repeat variables and recurse. `!p` is independent evidence against `p`, not negation by absence.

- `infer FACTS RULES [UPDATES]` reads optional `+` or `-` and a fact triple separated by tabs. All update candidates are grounded up front, then support changes propagate locally. After deletions the affected closure is cleared and rederived. A `tuple` gives local ID, triple, final base multiplicity, initial/final truth and proof count (`-1` for cycles or counting limits). `and` lists term ID, head, zero-based rule and premises. Alternative terms are OR. Inactive proofs remain inspectable. `review` reports explicit negative evidence alongside its positive counterpart. Require success and `end`; resource limits abort rather than returning a partial closure.
- `plan FACTS RULES COSTS` takes a nonnegative integer cost and a base triple per TSV row. Explicitly price prerequisites, including zero-cost conditions; unpriced inputs cannot seed a plan. `plan` gives tuple, minimum additive cost and selected term (`-1` for a base purchase). Each premise occurrence consumes its cost. This models independent inputs, not inventory reuse, random outcomes or server probabilities.
- `solve FILE` takes one disjunction per line, e.g. `!Wand Weapon`. All lines are required. Output is a satisfying assignment (`0` means free) or an inclusion-minimal conflicting clause set. These are caller assertions, not discovered game rules.
- `equal 'A 0 + B * neg neg' 'B A *'` compares exact symbolic postfix expressions under congruence, commutativity, neutral elements, zero multiplication, min/max idempotence, double negation and `ms_to_s` conversion. Division requires a positive integer literal. Other tokens are symbols. `unproven` is not inequality. Never use for rounded or floating-point game arithmetic.

`community FACTS KIND FIELD` clusters entities by typed neighbourhood votes. `embed FACTS KIND FIELD` emits normalized signed feature vectors. Use `*` (quoted) for all outgoing external entity links. `learn OLD NEW Item ItemClass ItemClass:Boots` compares a one- or two-condition clause, a one-hop neural classifier and the majority label. The label relation, target type, within-kind edges and literals are masked; only unseen source IDs with unambiguous labels are scored. Use only a single-valued relation and disjoint builds of the same game. `held_out` reports true positives, false positives, false negatives and true negatives. Scores are not calibrated probabilities.

`kg pareto PASSIVE PASSIVE IsNotable` minimizes edges and flagged entries, excluding the starting node. `kg connect PASSIVE PASSIVE ...` repeatedly connects the nearest remaining target to the growing tree. This is a shared-path heuristic, not an optimal allocation or an unlock check.

### Full modifier draft replay

```bash
.cache/goose/pypoe replay-mod 2 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 \
  1.0.1.2.2 .cache/pypoe2/1.0.1.2.2 SpellDamage1 Stat1Min Stat1Max
```

Re-render the English modifier draft for every subset of up to four selected `Level`, `MaxLevel` or `Stat1Min`…`Stat8Max` fields restored from the older client. Only private table bytes are changed. Each `trial` gives a bitmask (bit zero is the first field), exact match to the old and current drafts, body and review hold. `minimal` lists inclusion-minimal restorations reproducing the old draft, including label and output name. No match means these interventions were insufficient. The result concerns this exporter, not in-game causation.
