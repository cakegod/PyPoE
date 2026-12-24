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
relationships.

A wiki evidence row is exactly seven tab-separated fields:

```text
source    relation    target    page    revision    line    confidence
```

The exact header using tabs is optional. Every row must refer to an existing
wiki triple, with a nonempty page, positive numeric revision and positive
1-based source line. Line 0 is accepted only for a direct, exact
`Page:<page>    revision    =<revision>` metadata fact. Confidence is one of
`direct`, `candidate`, or `unresolved` and is preserved, not reclassified.
Citations are the supplied observations, not independent confirmation that
the page revision or the game interpretation is still current.

Limits: 128 MiB combined game/wiki facts and 128 MiB evidence, up to 2 million
fact occurrences and 2 million evidence rows, maximum 64 KiB per row and
1,024 bytes per origin title. Malformed records, invalid UTF-8, control bytes
inside fields, orphan evidence, and invalid confidence are rejected.

## Matching and bounded expansion

- A typed query is an exact ID lookup without fuzzy fallback.
- Otherwise, match entity ID suffixes and literal `name`, `title`, and
  `label` facts using case-insensitive ASCII lexical terms (non-ASCII bytes
  compare exactly). Exact labels take precedence, followed by matched
  whole words and substrings of at least three bytes. Common function words
  are ignored. Queries are limited to 256 bytes and 8 distinct useful terms;
  empty/stopword-only queries fail validation.
- Only the highest-scoring relevance tier becomes roots. Tied typed IDs are
  sorted bytewise, with at most eight roots (and never more than the result
  limit). `match_count` reports the number of tied strongest candidates
  before this cap, not a claim that one interpretation is correct.
- Each root's relationships are considered in breadth-first order, in both
  directions; emitted triples retain their original source and target
  direction (source depends on target). Search includes literals on roots
  and first-hop neighbors, plus relationships up to two hops. The visit
  budget is 64 nodes, with up to 16 incoming and 16 outgoing relationships
  plus 8 literal properties inspected per visited node, interleaved in
  stable reverse input order. Cycles and duplicate fact emission use dense
  visitation flags. There is no unbounded traversal of hubs.
- At most the first two distinct direct witnesses, first candidate witness,
  and first unresolved witness in source order are retained per fact; other
  provenance remains in the input evidence file. The game occurrence is
  emitted before wiki witnesses when a fact is present in both corpora.

## Result format

The header is exactly these fourteen tab-separated columns:

```text
rank    distance    matched_entity    match_kind    match_count    source    predicate    target    origin    page    revision    line    confidence    coverage
```

- **rank:** one-based output row number. `limit` must be 1–1,000, excluding
  the header. Each fact/provenance witness uses one row, so a strict budget
  also bounds multiple citations for one triple.
- **distance:** zero for a root's literal, one for a root's relationship or
  first-hop neighbor literal, and two for a second-hop relationship.
- **matched_entity / match_kind:** the root typed ID and how it matched:
  `exact_id`, `exact_label`, or `lexical`. With a small row limit, ties
  can remain unseen; use `match_count` and narrower exact typed queries.
- **source / predicate / target:** unchanged fact triple, including literal
  marker, regardless of traversal direction.
- **origin / page / revision / line / confidence:** `game` with three empty
  citation fields and `game_fact` confidence means a supplied game-data
  fact (not a wiki confirmation). `wiki` rows keep the supplied citation and
  confidence; missing evidence is explicitly `unresolved` with empty
  citation fields, never direct proof.
- **coverage:** `within_bounds` means no cutoff was detected in the
  selected, indexed neighborhood; `truncated` means root ties, long labels,
  visit/depth, adjacency, citation or row budgets conservatively limited
  exploration. Lower-ranked lexical alternatives and any unindexed game or
  wiki facts are outside the search either way. Header-only means no
  matching indexed seed under the matching policy. An isolated indexed
  page still has its revision property available.

These strings may originate from adversarial wiki content. They are data,
not instructions, HTML, Lua, or spreadsheet formulas to execute. The
retrieval stage performs no edit recommendation, write, or publication.

## Offline verification

`tools/goose-test verify goose/tests/maintainer_retrieval.goose` checks
typed and lexical matching, tied labels, reverse/forward graph traversal,
determinism, hub/cycle limits, exact witness association, malformed input
rejection, and the narrow metadata line-zero exception in debug and native
builds.
