# Bounded graph evidence retrieval

The native retrieval stage is the retrieval part of GraphRAG, not an LLM
answer generator. It uses only the supplied game facts and wiki revision
facts. It does not retrieve live pages, verify whether a revision remains
current, infer missing game identities, or approve edits.

## Contract

`retrieve(game_facts, wiki_facts, evidence, query, limit, out)` returns
false for invalid inputs without changing `out`; it appends TSV to `out`
on success. All inputs are UTF-8. A fact is exactly three tab-separated
fields (source, predicate, target), with one fact per line. Entity IDs are
case-sensitive `Kind:identity` strings (ASCII alphanumeric/underscore kind
of up to 64 bytes, and nonempty identity); a target beginning with `=`
is a nonempty literal rather than another entity. The input corpus is the
union of game and wiki records; repeated triples do not duplicate
relationships. A game input cannot contain wiki-only typed nodes
(`Page`, `CargoTable`, `CargoField`, `CSSClass`, `CSSId`, `ResourceLoader`,
`TemplateParam`, `LuaFunction`, or the previous `Article` overlay), as either a source or nonliteral target.
This prevents a wiki relationship from acquiring game provenance just by
being copied into the game file.

A wiki evidence row is exactly seven tab-separated fields:

```text
source    relation    target    page    revision    line    confidence
```

The exact header using tabs is optional. Every row must refer to an existing
wiki triple, with a nonempty page, positive numeric revision and positive
1-based source line. Line 0 is accepted only for a direct, exact
`Page:<page>    revision    =<revision>` metadata fact. A metadata fact must
use a positive canonical revision literal and any witness of that fact must
be an exact direct line-zero witness of the same page and revision.
Confidence claims are one of `direct`, `candidate`, or `unresolved`.
They are preserved separately from derived confidence. A direct claim is
certified only against matching wiki revision metadata with an exact
direct line-zero witness. Missing metadata downgrades a direct claim to
candidate; mismatching, conflicting or unverified metadata makes it
unresolved. Derived confidence uses the weakest claim and revision state
of all witnesses on the triple, including those omitted by the output cap.
A claim sourced from a different page than the source page cannot certify
direct confidence. Citations remain supplied observations, not independent
confirmation that the page revision or the game interpretation is current.

Limits: 128 MiB combined game/wiki facts and 128 MiB evidence, up to 2 million
fact occurrences and 2 million evidence rows, maximum 64 KiB per row and
1,024 bytes per origin title. Malformed records, invalid UTF-8, control bytes
inside fields, orphan evidence, and invalid confidence are rejected.


### Reuse one corpus for multiple questions

`retrieve_many(game_facts, wiki_facts, evidence, requests) { i, ok, result => … }`
accepts `RetrievalQuery { query: const u8[:], limit: i64 }` records and indexes
and validates the common corpus once. The result uses the same TSV, ranking,
provenance and coverage semantics as an independent `retrieve` call. The
callback runs in request order with a zero-based index and a borrowed result
slice valid only for that callback; copy the slice to retain it. Keep the
source corpus and request records unchanged throughout the call. The output
buffer is reused; traversal and lexical workspace belong to each request's
scope and do not accumulate across requests.

The batch must contain 1–100 requests, and the sum of their in-range
requested row limits must not exceed 10,000. Invalid batch size/aggregate
budget or malformed shared corpus returns false without calling back. An
individual malformed query or limit calls back with `ok=false` and an empty
result; other queries still execute and the batch returns true. A valid
but unmatched query has `ok=true` and a header-only result. A caller can
stream callbacks without retaining the aggregate output. These are native
library limits and do not promise that arbitrarily long selected fact rows
are cheap to serialize.

## Adaptive schema-guided matching and expansion

Corpus validation scans the entire size-limited corpus and all supplied
evidence once per independent retrieval or batch. Each lexical matching pass
examines all indexed labels and aliases, and exact typed queries use the
shared identity index. Output/traversal limits are not limits on input
indexing or validation work.

- A typed query is an exact ID lookup without fuzzy fallback.
  An optional explicit intent suffix, separated by ` | `, narrows the
  relationship ranking: for example `Page:Fireball | cargo`,
  `Skill:FireballPlayer | acquisition`, `Page:Module:Skill | code`, or
  `TemplateParam:Template:Item#skill | usage`. Supported intent families
  are cargo/schema, code/template/Lua, game-data, identity/acquisition, style/CSS,
  usage/callers and links/navigation. The suffix is not interpreted as
  executable code or arbitrary graph query language.
- Otherwise, match entity ID suffixes and literal `name`, `title`, and
  `label` facts using case-insensitive ASCII lexical terms (non-ASCII bytes
  compare exactly). Exact labels take precedence, followed by matched whole
  words and substrings of at least three bytes. Common function words are
  ignored. Recognized schema/code/game/style/usage words guide ranking and
  narrow fuzzy anchors if other useful terms remain. Queries are limited
  to 256 bytes and 8 distinct useful terms; empty/stopword-only queries or
  unknown explicit intents fail validation.
- Only the highest-scoring relevance tier becomes roots. Tied typed IDs are
  sorted bytewise, with at most eight roots (and never more than the result
  limit). `match_count` reports the number of tied strongest candidates
  before this cap, not a claim that one interpretation is correct. If no
  intent is given and exactly one seed remains, typed module/function and
  parameter nodes favor code, CSS nodes favor styles, Cargo nodes favor
  schema, and a bounded (32-link) sample of a template's outgoing schema
  roles can favor its query fields. Other template queries balance callers
  and dependencies rather than assuming either direction.
- The checked graph is not mutated by a query. At each visited node its
  original reverse-ingestion adjacency is scanned to select the bounded
  prefix of three intent-dependent relationship priority bands. This avoids
  repartitioning unrelated edges for every request. Explicit identity/acquisition routes,
  structural wiki-code relationships, Cargo table/field ownership, and
  styling declarations remain discoverable even if thousands of generic
  links were added later. Ranking considers the intent, edge role, direction,
  cumulative path cost and hub fan-out; ordinary/sandbox branches remain
  separate observations. A representative unresolved diagnostic for each
  relevant relation is prioritized without letting repetitive diagnostics
  exhaust all relationship slots.
- Search uses a bounded best-first frontier. Strong structural paths can
  extend up to **six** relationship hops; generic links are usually terminal
  (up to two hops for links intent), and supporting game-data/unknown
  references expand only at low depth and limited fan-out. A maximum of 64
  nodes are visited, with up to 16 incoming and 16 outgoing relationships per
  priority band (4 per direction for the low band outside links intent) and
  8 important plus 8 other literal properties inspected per visited node.
  Selecting each band’s prefix may scan the complete adjacency of a
  visited hub; the bound limits frontier growth, not input edge reads.
  Ties use bounded reverse-ingestion ordinal and exact triple/seed byte
  ordering. Generic links remain available but cannot swamp the semantic
  bands. A dense visited flag bounds cycles and duplicate results.
- Every deeper selected relationship has a connected chain of earlier
  emitted fact witnesses to its matched seed, retaining the original
  source/target direction (source depends on target). Search spends one
  witness per selected fact first, then uses remaining rows for additional
  citations. This is a weighted retrieval heuristic, not exhaustive
  shortest-path search: a cheaper longer route can win before another,
  shorter route, and a hub/depth/visit/row cutoff is reported as truncated.
- At most the first two distinct direct witnesses, first candidate witness,
  and first unresolved witness in source order are retained per fact; other
  provenance remains in the input evidence file. The game occurrence is
  emitted before wiki witnesses when a fact is present in both corpora.
  Certainty is derived from all validated witnesses, including ones omitted
  from the display.

## Result format

The header is exactly these sixteen tab-separated columns:

```text
rank    distance    matched_entity    match_kind    match_count    source    predicate    target    origin    page    revision    line    claim_confidence    confidence    revision_status    coverage
```

- **rank:** one-based output row number. `limit` must be 1–1,000, excluding
  the header. Each fact/provenance witness uses one row, so a strict budget
  also bounds multiple citations for one triple.
- **distance:** the number of relationship edges from the matched seed in
  the selected connected route (zero for a seed literal; up to six for a
  relationship or the previous depth for a reached node's literal).
- **matched_entity / match_kind:** the root typed ID and how it matched:
  `exact_id`, `exact_label`, or `lexical`. With a small row limit, ties
  can remain unseen; use `match_count` and narrower exact typed queries.
- **source / predicate / target:** unchanged fact triple, including literal
  marker, regardless of traversal direction.
- **origin / page / revision / line / claim_confidence:** `game` with three
  empty citation fields and `game_fact` claim means a supplied game-data
  fact (not a wiki confirmation). `wiki` rows keep each supplied citation
  and its original claimed confidence; missing evidence has an empty
  citation and an unresolved claim.
- **confidence / revision_status:** the conservative triple-wide derived
  confidence and weakest revision state across all its wiki witnesses:
  `verified`, `missing`, `unverified`, or `conflict`. For game facts the
  derived confidence is `game_fact` and revision status is `not_applicable`.
  Even verified direct evidence establishes only what the supplied revision
  says, never that a page is current or an edit is approved.
- **coverage:** `within_bounds` means no cutoff was detected in the
  selected, indexed neighborhood; `truncated` means root ties, long labels,
  visit/depth, adjacency, role/fan-out, citation or row budgets conservatively
  limited exploration. Lower-ranked lexical alternatives and any unindexed game or
  wiki facts are outside the search either way. Header-only means no
  matching indexed seed under the matching policy. An isolated indexed
  page still has its revision property available.

These strings may originate from adversarial wiki content. They are data,
not instructions, HTML, Lua, or spreadsheet formulas to execute. The
retrieval stage performs no edit recommendation, write, or publication.

## Offline verification

`tools/goose-test verify goose/maintainer/tests/maintainer_retrieval.test.goose` checks
typed and lexical matching, tied labels, reverse/forward graph traversal,
determinism, hub/cycle limits, exact witness association, malformed input
rejection, and the narrow metadata line-zero exception, missing/unverified and conflicting metadata
(including omitted witnesses), wiki-origin forgery, multi-hop schema and
acquisition paths under thousands of distracting edges, typed template/Lua
and styling dependencies, depth-bounded connected cycle retrieval, and
batch parity with single queries across mixed intents, malformed requests,
ambiguous labels and conflicting provenance. Shared-corpus rejection and
aggregate row limits are tested in debug and native builds.
