# Offline wiki maintainer graph (native Goose)

This experimental, read-only command combines independently extracted game facts
and evidence anchored to saved MediaWiki revisions. It does not update the wiki,
render Lua/templates, prove gameplay mechanics, or recommend an automatic edit.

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

Query emits a bounded TSV view of neighboring facts/citations. The
`claim_confidence` column preserves the supplied witness label; `confidence`
is conservative after checking provenance. `revision_status=verified` means
the citation is internally consistent with the supplied page's revision
metadata, not verified against a live wiki. Missing metadata downgrades a
claim; missing revision witnesses or conflicting revisions remain unresolved.
`coverage` describes traversal bounds, not factual completeness. Optional
`ENTITY | intent` (game/identity, cargo/schema, code/template/Lua, style/CSS,
usage/callers, acquisition, links) selects relationship-aware ranking without
changing the source facts. Plain queries remain supported.

`context` accepts the ranked TSV and exact saved source snapshots; it returns
a byte-bounded JSON data envelope, not an instruction prompt. It preserves
input claim/confidence separately from its effective source verification.
Source passages are explicit untrusted data and cite exact page/revision/line
ranges; a matched saved revision alone does not establish an extracted claim.
Re-extraction must reproduce the triple, source line and supplied witness
qualifier before it can retain the original confidence. Forged, stale,
missing, conflicting or unavailable citations are reported instead of
silently attached to a valid source line. Revision metadata is not a content
excerpt. No claim is promoted by packing.

### Reusable retrieval, prose and captured corpus

`query-batch` validates the shared graph/evidence once, then executes each
request independently in order. Supply a JSON array, for example:

```json
[
  {"query": "Skill:FireballPlayer | game", "limit": 50},
  {"query": "CargoTable:skill | cargo", "limit": 20}
]
```

Only `query` (string) and `limit` (integer) are accepted. Each JSONL
response contains the one-based `index`, original query and limit, `ok`
and a `tsv` string (exact one-shot query result, or null on query failure).
Malformed shared input, malformed request-file shape, and aggregate budget
violations fail before emitting rows. A failed individual query does not
abort later requests. Results stream one at a time; a consumer should still
check process exit status.

`prose TSV_OR_DASH QUERY LIMIT BYTE_LIMIT API_JSON...` searches article
source passages rather than treating game or wiki graph edges as all of the
available knowledge. Use `-` for lexical-only ranking; a retrieval TSV adds
a bounded hint from matching page/revision evidence. Returned excerpts are
literal source ranges (byte offsets are zero-based, end-exclusive; line
numbers are one-based), not rendered content or validated mechanic claims.
The confidence remains lexical candidate even with a graph hint. Query
terms, omitted passages, and limits are reported in the JSON envelope;
budget exhaustion is not evidence that an answer is absent.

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

The `api` format requires page IDs and exact revision content; `jsonl`
accepts decompressed Python snapshot rows. An optional `sha256` pins the
exact unchanged batch bytes and is checked when reading a source. Legacy
specifications without a pin remain explicitly unpinned; active-generation
sources always require pins and absolute paths in exact manifest order. The aggregate source limit is 8 GiB. An inventory is a consolidated
saved `query.pages` response containing pageid, ns, title and lastrevid,
without continuation. A missing page in a partial corpus is unobserved, not
deleted; `absent_from_after_scope` or `absent_from_before_scope` requires
independently verified complete namespace membership on the missing side.
These labels do not establish chronological direction or a deletion. The manifest binds batch bytes, source ordinals and
content digests; it does not authenticate the declared site. Exact unchanged
batch bytes can reuse parsed metadata when comparing two corpora.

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
question manifest in `goose/tests/fixtures/maintainer/eval.json`:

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


## Reconstructed maintenance workflows

These offline commands extend the earlier graph viewer. Their output is a
review aid, not a writing tool. Game, exported-draft, lexical wiki, saved
parse/Cargo, and raw data sidecars retain distinct evidence scopes. Never feed
candidate variant sidecars into the ordinary lexical index as direct facts.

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
Indexing never establishes complete namespace inventory. Local locator files
are metadata-only, require JSONL shards, and verify exact selected row bytes
and source identity against the indexed offsets; they are not an authenticated
proof of unselected shard membership. Investigation accepts up to 32 typed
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
`mod`, `passive`), `build`, `sha256`, `records`. Projection retains exported
fields as declared export data. Variant binding requires a unique consistent
metadata+skill+class combination across distinct pinned builds and supplied
current article scope; emitted candidate facts are **not direct identities**.
Bound patch triage derives candidate routes from the supplied source and both
pinned draft streams, not arbitrary candidate TSVs. Candidate identities stay
held reviews even when their raw draft and source coordinates match.
Numeric field edits are review proposals against the exact captured fields;
no automatic edits. Field lineage consumes `language`, `sources` containing
`table`, `logical_path`, `path`, `sha256` for exact game data; only supported
source fields and native transform semantics are reproduced. Unknown data
and unsupported transforms remain unresolved.

### Raw client/official artifact source coordinates

```sh
maintainer passive-topology topology-spec.json topology
maintainer world-lineage world-spec.json world
maintainer quest-lineage quest-spec.json quest [captured-wiki.json ...]
maintainer crafting-lineage crafting-spec.json crafting
maintainer official-tree tree-capture.json data.json tree
```

Raw specifications have the exact declared `build`, `layout_sha256`,
`language` (omitted for passive topology), and `tables` array of
`{ "name": "<logical DAT table>", "path": "<saved bytes>", "sha256": "<pin>" }`.
Passive topology additionally uses `graphs` with logical graph names. Each
command requires its explicit schema-derived source table set, verifies each
file's digest and joins by raw row/identity coordinates. Optional authored
quest review reads captured exact current wiki fields and never infers
eligibility, vendor inventory, or a grant. Official tree metadata is declared
Git `revision` and exact file `sha256`, not an installed client build. Sidecar
output uses `.sources.tsv` and `.topology.tsv`/`.world.tsv`/`.quest.tsv`/
`.crafting.tsv`/`.tree.tsv`; optional quest `.authored.tsv`. A graph position,
source row, property or description literal is not a playable prerequisite,
mechanic confirmation or edit instruction. All publication is to new local
paths only.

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
goose/tests/maintainer_*.goose --jobs 1 --suite-jobs 1`); the standard runner
keeps debug/native assertion and failure reporting intact.

For a composite source-bound table task, see [maintenance tasks](maintainer-task.md).
