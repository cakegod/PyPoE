# Source-bound game-data review

These offline sidecars supplement the wiki dependency graph. They preserve
source-local observations, not authoring or publication permission. Source
digests bind caller-supplied bytes; a declared build, language or Git revision
is not authenticated solely by a digest.

## Raw client captures

For world, quest and crafting lineage, supply a JSON specification with
`build`, `layout_sha256`, `language`, and `tables` (an array of exact logical
table names, paths and SHA-256 values). The expected layout digest is from
the shipped PoE 2 schema catalogue. Each required DAT file is checked before
projection; duplicates, missing names, layout mismatches and invalid selected
cells fail closed. Maximum source file size 64 MiB, total 512 MiB, one million
raw rows, report 256 MiB.

- `world-lineage SPEC PREFIX`: fourteen pinned source tables, directional area
  connections, ParentTown, act, encounter, monster, pack, map and ascendancy
  observations. Explicit flags and weights remain raw. Exporter-policy
  candidates are labeled separately; no actual playable route or availability
  inferred.
- `crafting-lineage SPEC PREFIX`: seventeen pinned sources, including Essence
  outcomes/weights, SoulCore ordinary and bonded stat slots, jewel outcomes,
  Blight ingredients/results. Repeated raw occurrences and mismatched array
  shapes remain visible. Parallel slots are paired only when declared and
  checked. They are not probabilities, recipe eligibility or guaranteed grants.
- `quest-lineage SPEC PREFIX [API_JSON...]` (or `--source-spec WIKI_SPEC`): fourteen pinned sources, raw
  display rewards, concrete rewards, flags, states, NPC talk and static reward
  stat slots. A concrete reward-to-offer-to-quest row chain is a candidate.
  Optional authored review compares explicit currently captured item/quest IDs
  and exact numbered argument source ranges. A matching chain is not proof of
  a grant, vendor inventory, class eligibility, or named unique identity.
- `passive-topology SPEC PREFIX`: supply `build`, `layout_sha256`, fixed
  `tables`, and `graphs` arrays of name/path/SHA. Graph names must match
  literal PassiveSkillTrees graph paths. Stored roots, node and group positions,
  arcs/splines, DAT row candidates, owner/override and variant references remain
  separate observations. Missing captures and ambiguous IDs are not resolved
  by guessing; a skipped oversized PSG edge list is rejected. No topology
  traversal is interpreted as gameplay prerequisites.

Outputs include `.sources.tsv` and the domain TSV; optional quest authored
review adds `.authored.tsv`. Each raw row has source ordinal, locator, entity,
relation, value, detail, certainty. Raw row references are local to the pinned
capture. Do not mix these rows into ordinary transitive dependency facts.

## Official tree

`official-tree CAPTURE_JSON DATA_JSON PREFIX` accepts the SHA-256 and exact
40-character lowercase Git revision of saved `data.json` from
[grindinggear/poe2-skilltree-export](https://github.com/grindinggear/poe2-skilltree-export).
It writes `.sources.tsv` and `.tree.tsv`. The two JSON maps (node positions and
skill overrides) remain separate even when IDs overlap. It preserves ordered
stored adjacency, explicit unlock constraints, owner/class/choice overrides,
literal flags, names and stat arrays; no AND/OR rule, pathability or effective
owner inferred. Explicit empty arrays differ from absent fields.

Nested granted-skill display objects retain literal names, descriptions, tab
and page stats, and structured display property records. Exact JSON locators
include variant, tab, page and stat ordinals. Nullable fields and empty arrays
are preserved. The bounded property records preserve names, ordered
string/integer value tuples, displayMode and optional type; unfamiliar members
and malformed tuple shapes are rejected. Repeated display bodies at different
source coordinates are not independent buffs or grants. Display names do not
prove internal skill IDs; display properties are not verified engine values.
Input capped at 16 MiB and output at 64 MiB.

## Export and variant review

`project-drafts CAPTURE_JSON DRAFT_STREAM PREFIX` accepts declared `topic`
(item, gem, mod or passive), `build`, `sha256`, `records`. It validates the
complete numbered draft stream and stable explicit identities, including
exclusive gem base-item aliases and explicit variant suffix. Output facts
label draft-derived properties/dependencies separately from raw DAT facts;
the fields TSV retains exact JSON-encoded exported field values, ordinal,
topic, build and source digest. No named unique identity inferred from a base
item. Unsupported multiline text remains a literal field, not a graph node.

`bind-variants OLD_CAPTURE OLD_DRAFTS NEW_CAPTURE NEW_DRAFTS PREFIX API_JSON...`
(and the corresponding source-spec adapter) builds both pinned gem indexes.
An article without an explicit variant is a candidate only if its current
revision, literal metadata, skill and class match a unique identical explicit
variant in both builds. Changed/ambiguous/held identities and competing
supplied wiki articles are held. The output binds title, page and revision,
body SHA, lines, exact old/new keys and both draft pins. Candidate facts must
remain a separate review overlay; they are not direct wiki identities or proof
of site-wide uniqueness.

## Verification scope

Fresh reconstructed native-language debug tests cover SHA-256 boundary
vectors from independent Python hashlib, strict official JSON and nested
property tuples, synthetic schema-derived crafting/world/quest/passive inputs,
exact source pins, malformed graph bytes, draft aliases/ranges/cost shapes,
variant competition and authored quest source ranges. Real client and prior
official snapshots and the prior benchmark artifacts are not included in this
checkout. Re-run independent exact-pin and optimized native gates before
claiming real-client or performance parity.
