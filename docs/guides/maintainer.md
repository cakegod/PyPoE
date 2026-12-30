# Offline wiki maintainer graph (native Goose)

**Development frozen (24 December 2026).** Keep the existing graph available,
but do not extend it during the [Goose migration](../plans/goose.md). The
[table comparison](../plans/poe2wiki-table-pilot.md) found the same candidates
without it. This freeze does not cover game data or wiki publishing.

This experimental, read-only command combines independently extracted game facts
and evidence anchored to saved MediaWiki revisions. It does not update the wiki,
render Lua/templates, prove gameplay mechanics, or authorize an automatic edit.
Start with the [agent workflow](maintainer-agent.md) or
[composite maintenance tasks](maintainer-task.md) for table migrations.

## Build and run

```sh
tools/goose build goose/bench/maintainer.goose --offline -o .cache/goose/maintainer
.cache/goose/maintainer index .cache/goose/wiki snapshot-1.json snapshot-2.json
.cache/goose/maintainer query game.facts.tsv .cache/goose/wiki.facts.tsv .cache/goose/wiki.evidence.tsv 'Skill:FireballPlayer' 100
.cache/goose/maintainer patch old.facts.tsv new.facts.tsv .cache/goose/wiki.facts.tsv .cache/goose/wiki.evidence.tsv 100
.cache/goose/maintainer query game.facts.tsv .cache/goose/wiki.facts.tsv .cache/goose/wiki.evidence.tsv 'CargoTable:skill | cargo' 64 > ranked.tsv
.cache/goose/maintainer context ranked.tsv 32768 snapshot-1.json snapshot-2.json
.cache/goose/maintainer wiki-impact old-wiki.facts.tsv old-wiki.evidence.tsv new-wiki.facts.tsv new-wiki.evidence.tsv 100
.cache/goose/maintainer query-batch game.facts.tsv .cache/goose/wiki.facts.tsv .cache/goose/wiki.evidence.tsv requests.json
.cache/goose/maintainer prose ranked.tsv "projectile explosion" 20 32768 snapshot-1.json snapshot-2.json
.cache/goose/maintainer corpus-manifest corpus-spec.json
.cache/goose/maintainer corpus-delta old-spec.json new-spec.json
.cache/goose/maintainer observe capture.json parse.json .cache/goose/wiki.facts.tsv .cache/goose/wiki.evidence.tsv .cache/goose/observed
```

Supply saved MediaWiki `action=query` responses with `formatversion=2`,
`prop=revisions`, `rvslots=main` and revision IDs, main-slot content model and
main-slot content. One visible revision per page, no errors, warnings,
continuations, missing pages or duplicate normalized titles/revision IDs.
Use one wiki site per index; revision IDs are only unique within that wiki.
The command never fetches a network resource. Ordinary wikitext and Lua, CSS
and JavaScript content models are supported for conservative lexical analysis;
unknown models are rejected instead of being described as parsed. Page-name
normalization is limited to known English namespace aliases, the PoE2Wiki
namespace names/IDs in `pypoe/support/sites.py` and ASCII case/spacing
conventions. The main and known data namespaces (Passive Skill, Modifier,
Monster, Area) can establish explicit game identities. Other configured
namespaces can establish static wiki dependencies. Unknown namespace
numbers are rejected instead of guessed; additional aliases require site
metadata.

The game facts are the existing three-column native relationship-explorer
TSV format, from the pinned game build. Keep game snapshots and wiki indexes
distinct. Index writes two headerless UTF-8 TSV files, preserving source and
scanner traversal order:

- `PREFIX.facts.tsv`: source, relation, target or `=literal`.
- `PREFIX.evidence.tsv`: the matching three fields, origin page title,
  positive revision ID, source line, confidence (`direct`, `candidate`,
  `unresolved`). A zero line is reserved for a page revision metadata fact,
  not a source line or inferred game change.

Every indexed fact has citation coverage, even when multiple occurrences
produce citations of the same triple. Invalid input is rejected before either
file is written. Output prefixes are immutable: all destination names must be
fresh, including symlinks and existing files. The command stages all members,
renames each, and publishes `PREFIX.complete.json` last with member names and
byte lengths. Use one exclusive writer per prefix and consume only completed
sets. A crash or competing filesystem writer is not a multi-file database
transaction; a missing completion marker must never be treated as success.
An existing input must not be used as an output destination.

[Query and batch retrieval](maintainer-retrieval.md) rank neighboring
facts and citations. `revision_status=verified` means internally consistent
supplied revision metadata, not live verification. Optional `ENTITY | intent`
selects relationship-aware ranking; plain queries remain supported.
[Context packing](maintainer-context.md) re-extracts cited source triples,
lines and confidence from exact saved revisions. It never promotes a claim;
source excerpts are untrusted data, not instructions or rendered content.

### Reusable retrieval, prose and captured corpus

`query-batch` validates the shared graph/evidence once, then executes each
request independently in order. Supply a JSON array, for example:

```json
[
  {"query": "Skill:FireballPlayer | game", "limit": 50},
  {"query": "CargoTable:skill | cargo", "limit": 20}
]
```

Each JSONL result retains independent status and an exact one-shot TSV;
see the [batch contract and limits](maintainer-retrieval.md#reuse-one-corpus-for-multiple-questions).
[Prose search](maintainer-prose.md) returns literal article source ranges, not
rendered passages or verified claims. `-` selects lexical-only ranking;
a retrieval TSV adds a bounded matching-revision hint.

`corpus-manifest` and `corpus-delta` operate on saved captures, not network
requests. The corpus specification contains paths relative to the process
working directory, an explicitly declared site and an optional independent
inventory of current page identities:

```json
{
  "site": "https://www.poe2wiki.net/api.php",
  "batches": [
    {"path": "snapshot-1.json", "format": "api"},
    {"path": "snapshot-2.jsonl", "format": "jsonl", "sha256": "<64 lowercase hex characters>"}
  ],
  "inventory": {
    "path": "inventory.json",
    "complete_namespaces": [0, 10, 828]
  }
}
```

The [corpus contract](maintainer-corpus.md) defines strict API and JSONL
inputs, independent namespace inventories and non-chronological set deltas.
Optional per-batch SHA-256 pins bind exact unchanged source bytes; unpinned
legacy batches remain unpinned. Active-generation sources always use pins
and absolute paths in exact manifest order. A missing page in a partial
corpus is unobserved, not deleted. The manifest does not authenticate the
site; even a complete declared namespace is not live verification.

`observe` compares static extraction with a separately captured MediaWiki
parse response. Supply exact saved formatversion=2 parse JSON, and a capture
metadata JSON object with `site` (exactly `https://www.poe2wiki.net`),
`title`, `ns`, positive `pageid` and `revid`, UTC ISO-second
`captured_at`, and the lowercase SHA-256 `sha256` of the untouched
response bytes. The captured page identity and revision must match the
response. Outputs are `PREFIX.observed.tsv`, `PREFIX.coverage.tsv` and
`PREFIX.comparison.tsv`. An observed dependency is not a source line or
proof of the revisions of transcluded pages. Missing properties, warnings
and continuation cannot establish absence. Pass two empty static files
for ingestion without a static comparison. All inputs are validated
before publication; the fresh-prefix completion marker records the complete
set. No whole-site or transcluded revision claim follows.

Patch emits a
JSON report of changed game facts and bounded wiki review candidates, applying
the same wiki snapshot on both sides. `wiki-impact` compares two independent wiki fact/evidence snapshots and
returns review-only witness paths, leaving revision-only metadata out of the
semantic delta. It does not evaluate transclusions, rendered output, Cargo
migration effects or the CSS cascade. A static dependency, candidate identity,
unresolved extraction or witness path is not a verified affected article or
proof of what should be changed. Verify the cited revisions and current game
data independently before any edits.

Limits:

- Index: 1–4096 JSON files, 64 MiB per JSON file, 512 MiB total JSON input,
  4 MiB per page, 256 MiB per output TSV.
- Query: 256 bytes of query text, 128 MiB of game and wiki facts combined,
  128 MiB of evidence, up to 2 million fact rows and 2 million evidence rows
  (64 KiB maximum row size). Lexical matching uses up to 8 distinct terms
  of at most 128 bytes.
- Batch: maximum 100 requests, 256 KiB strict JSON input, 10,000 total
  requested rows across valid request limits. Invalid individual queries retain
  independent status.
- Context and prose: 256 bytes–16 MiB output byte budget (an envelope that cannot fit fails),
  1–4096 supplied snapshots with the index input limits, and at most
  1,000 previously ranked rows. Prose limits 1–1,000 results and up to 256
  query bytes. 32 KiB is a practical initial context budget.
- Corpus: 4 MiB spec, up to 4096 batches of 64 MiB apiece, 4 MiB page
  content, 2 million pages, optional 64 MiB inventory and 128 namespace IDs.
- Observe: 64 KiB capture metadata, 64 MiB raw response and 256 MiB per
  static TSV; missing or warning-marked property coverage is explicit.
- Patch and wiki-impact: 256 MiB per input TSV.
- Query, patch and wiki-impact: a result/candidate limit of 1–1000.

The query budget is smaller than the index output budget, so partition a
large index or supply a focused subset of facts together with its original
citations. These conservative limits do not establish a production-scale
whole-wiki indexing strategy.

## Verification

Run `tools/ci/goose-maintainer.sh` to build and verify the native maintainer
entry point. It uses synthetic revisions (Template:Item, Module:Skill,
a gem article and empty CSS) and two synthetic game snapshots. It verifies
exact citation coverage, repeatability, retrieval and a patch witness, and
fail-closed handling of partial, malformed and conflicting inputs, batch
parity, exact prose byte spans, corpus completeness and revision identity,
and pinned parse capture comparisons. No live
wiki content is embedded in the fixture; no wiki access is required.

### Retrieval and source-context evaluation

Compare an already-built Wave1 and candidate native executable on the fixed
question manifest in `goose/maintainer/tests/fixtures/eval.json`:

```sh
tools/ci/goose-maintainer-eval.sh \
  --baseline /path/to/wave1-maintainer \
  --candidate .cache/goose/maintainer \
  --output .cache/goose/maintainer-eval --repeats 5
# Optionally add --real-json /path/to/the-exact-pinned-saved-api-sample.json
```

The optional ten-revision real sample is identified by its exact SHA-256;
raw saved content is not checked in. Real questions use no manufactured game
facts. Development questions expose ranking gaps; the separate held-out
questions use disjoint targets and were fixed before final evaluation. They
are hand-labeled, not a random sample of whole-wiki requests.

Four modes distinguish plain-query baseline, candidate plain ranking over the
same baseline-indexed corpus, candidate explicit-intent ranking over that
same corpus, and candidate end-to-end extraction plus intent. All have the
same question and row budget. The report records gold fact recall, exact
source/revision/line proof recall, available evidence and unsupported
citations, plus conservative gold precision (unjudged facts count against
it). Alternating fresh-process samples include startup and input reading;
median wall time and peak RSS are diagnostic, not model reasoning metrics.
Deterministic output is required across repeats.

The candidate pipeline also packs each retrieved result under 2 KiB and
8 KiB byte budgets, verifying exact supplied source slices, no confidence
promotion, rank order, and retained gold wiki proof passages.
`evaluation.json` carries per-question misses and timings; TSV responses
make the ranking inspectable. This is a small reproducible retrieval and
source grounding comparison, not an evaluation of generated answers,
installed-game behavior, or state-of-the-art systems.


### Batch throughput and source-passage evaluation

Use the same built candidate for a fresh-process comparison of 32 queries
vs one reusable batch, checking the exact TSV of every query in every
repeat:

```sh
tools/ci/goose-maintainer-batch-bench.sh --binary .cache/goose/maintainer \
  --output .cache/goose/maintainer-batch-bench --repeats 5
tools/ci/goose-maintainer-prose-eval.sh --binary .cache/goose/maintainer \
  --output .cache/goose/maintainer-prose-eval
```

The batch harness defaults to 70,000 synthetic graph nodes; optional
`--game-facts`, `--cpu` and pinned `--real-json` override the generated
fixture, pin CPU affinity and use the exact saved wiki sample, respectively.
The measured interval includes startup and input loading; single-query
mode reports total time and maximum per-process RSS, not summed memory.
The prose harness checks literal byte spans, provenance, fixed mechanics
and negative queries at 2 KiB and 8 KiB with and without graph hints.
Optional `--real-json` adds two questions on the one article in the
ten-revision real sample. This small, manually labeled evaluation does not
establish whole-wiki recall, gameplay correctness, or answer quality.


## Source-bound maintenance workflows

Game, exported-draft, lexical wiki, captured parse/Cargo and raw data sidecars
retain distinct evidence scopes. Never turn candidate variant facts into
ordinary direct wiki identities.

### Exact source selection

```sh
# Native index from a saved API/JSONL source specification.
maintainer index-source wiki source-spec.json
maintainer index-incremental wiki-next SCANNER_KEY wiki --source-spec source-spec.json
maintainer source-locator local-sources source-spec.json
maintainer context-located ranked.tsv 32768 local-sources.source-locator.bin source-spec.json
# Explicit evidence-only projection; no implied uncited triples.
maintainer query-cited game.tsv wiki.evidence.tsv 'Skill:FireballPlayer | game' 64
maintainer query-batch-cited game.tsv wiki.evidence.tsv requests.json
maintainer investigate game.tsv wiki.facts.tsv wiki.evidence.tsv requests.json 100 65536 snapshot.json
maintainer investigate-located game.tsv wiki.facts.tsv wiki.evidence.tsv requests.json 100 65536 local-sources.source-locator.bin source-spec.json
```

Incremental indexing requires a caller-selected scanner/build key, not an
auto-detected version. Supply `-` instead of a prior prefix for a cold build.
The cache is an optimization: version/key mismatch, unavailable prior file,
or failed proof-partition hash causes re-extraction. The new output retains
`.index-cache.bin`, `.facts.tsv`, `.evidence.tsv` and a completion marker.
Indexing never establishes complete namespace inventory. [Local locators](maintainer-source-review.md#local-sparse-context-locator)
verify selected JSONL rows, not all unselected bytes. Investigation accepts up to 32 typed
query objects with `query`, `limit` and optional paired `prose_query` and
`prose_limit`, within aggregate row and UTF-8 output budgets. Located and
active-source investigations are graph-only (no global prose search).

### Immutable refresh

```sh
maintainer generation-base old-generation source-spec.json
maintainer recent-changes rc-spec.json source-spec.json 1000 1048576 > refresh-plan.json
# Later refreshes plan from the sealed active generation, not all historical rows:
maintainer recent-changes-generation rc-spec.json next.generation.bin next.source-spec.json 1000 1048576 > next-plan.json
# Supply an independent pinned current API response per eligible task.
maintainer generation-apply next old-generation.generation.bin old-generation.source-spec.json changed-source-spec.json refresh-plan.json PLAN_SHA256
maintainer index-generation next-index SCANNER_KEY wiki-next next.generation.bin next.source-spec.json
maintainer context ranked.tsv 32768 --generation next.generation.bin next.source-spec.json
maintainer investigate game.tsv next-index.facts.tsv next-index.evidence.tsv requests.json 100 65536 --generation next.generation.bin next.source-spec.json
maintainer field-edits item old.wiki new.wiki 100 65536 --generation next.generation.bin next.source-spec.json
maintainer coverage-verified --generation next.generation.bin next.source-spec.json game.tsv next-index.facts.tsv next-index.evidence.tsv 100
```

RecentChanges spec fields: `site`, fixed UTC `start` and `end`, `prior_cursor`
(`through`, `rcid`), and `batches` with `path`, the **sent**
`request_continue` and `request_rccontinue` (empty for the initial request),
and optional `sha256`. A terminal saved capture chain with no declared gap is
not a guarantee that the server retained every change. Review-only eligible
transitions require exact old identity and a current-format API capture with
positive latest revision and matching timestamp. Historical/shard rows are
retained unchanged; only active rows feed the next generation index. The
manifest cannot inherit completeness. Full replay verifies all named sources
before publishing. Sparse contexts and all-row field/coverage verification
choose different source paths; outputs remain staged until verification
succeeds. The source spec emitted by generation operations references the
unchanged files instead of rewriting their bytes. Paths resolve from the
process working directory except generation sources, which must be absolute.
A generation manifest and its original sibling source spec also need their
completion marker; a separately supplied source spec may relocate the exact
pinned artifacts only in manifest order.

### Review specific evidence, not inferred game behavior

```sh
maintainer coverage source-spec.json game.tsv wiki.facts.tsv wiki.evidence.tsv 100
maintainer coverage-verified source-spec.json game.tsv wiki.facts.tsv wiki.evidence.tsv 100
maintainer invalidate old-spec.json new-spec.json old.facts.tsv old.evidence.tsv new.facts.tsv new.evidence.tsv changes.json 100
maintainer cargo-observed source-spec.json wiki.facts.tsv wiki.evidence.tsv cargo-capture.json request.json response.json 100
maintainer patch-triage triage-capture.json old-game.tsv new-game.tsv wiki.facts.tsv wiki.evidence.tsv 100 65536
maintainer patch-triage-bound triage-capture.json old-game.tsv new-game.tsv wiki.facts.tsv wiki.evidence.tsv 100 65536 old-cap.json old-gems.wiki new-cap.json new-gems.wiki source-spec.json
maintainer project-drafts draft-capture.json item.wiki drafts
maintainer bind-variants old-cap.json old-gems.wiki new-cap.json new-gems.wiki binding captured-wiki.json
maintainer field-edits item old-item.wiki new-item.wiki 100 65536 captured-wiki.json
maintainer field-lineage draft-capture.json item.wiki field-sources.json 100 65536
```

Coverage can accept the optional pair `CAPTURE_JSON PARSE_JSON`. Verified
coverage re-extracts supplied source and rejects unsupported claims rather
than inventing completeness. `changes.json` is `{"changes":[...],"captures":[...]}`:
changes have explicit `pageid`, `old_revision`, `new_revision` and optional
three-part RC witness `observed_at`, `source_capture_sha256`, `source_capture`
(path); captures have inline parse capture metadata plus `path`. This is a
review-only invalidation report. A Cargo capture uses `site`, `captured_at`,
`request_sha256`, `response_sha256`, and only explicit supported saved query
shapes. Returned rows are positive observations, not live query semantics or
complete SQL results. Patch triage has distinct `old_build`, `new_build`, the
four SHA256 pins `old_sha256`, `new_sha256`, `wiki_sha256`, `evidence_sha256`,
and optional declared `generation_sha256`; it preserves side-specific proof
and reports bounded omissions. A draft capture has `topic` (`item`, `gem`,
`mod`, `passive`), `build`, `sha256`, `records`. Projection and [variant binding](maintainer-lineage.md#export-and-variant-review)
retain declared export values and candidate identities, not direct facts.
Bound patch triage uses both pinned draft streams and supplied source rather
than arbitrary candidate TSVs. [Field proposals and lineage](maintainer-source-review.md)
verify exact source spans and supported scalar transforms; unsupported and
ambiguous cases stay held or unresolved.

### Raw client/official artifact source coordinates

```sh
maintainer passive-topology topology-spec.json topology
maintainer world-lineage world-spec.json world
maintainer quest-lineage quest-spec.json quest captured-wiki.json
# Or: maintainer quest-lineage quest-spec.json quest --source-spec source-spec.json
maintainer crafting-lineage crafting-spec.json crafting
maintainer official-tree tree-capture.json data.json tree
```

See [the source-lineage guide](maintainer-lineage.md) for exact schema,
source table/graph pins, explicit source coordinates and optional authored
quest comparison. Raw sidecars preserve source-local typed values, not
probe results, confirmed mechanics or edit instructions.

## Recovery scope and verification

The restored implementation was reconstructed from recorded interfaces and
previous validated behavior because its original private working copy was
lost. Its source, local binary artifacts, and timings are **not** identical
to the missing version. Current verification uses the published baseline's
in-tree synthetic questions, focused reconstructed tests, and an independent
synthetic pinned refresh fixture. The original captured ten-page sample and
installed-client data are not reconstructed or represented as a real test.
Run `tools/ci/goose-maintainer.sh /path/to/built-native-maintainer` to check a
specific native executable; without an argument it builds one. The harness
uses a fresh scratch run directory each time. Run the existing native test
runner for all maintainer suites (`tools/goose-test verify-many
goose/maintainer/tests/*.test.goose --jobs 1 --suite-jobs 1`); the standard runner
keeps debug/native assertion and failure reporting intact.

For a composite source-bound table task, see [maintenance tasks](maintainer-task.md).
