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
file is written. Each file is replaced atomically, but two distinct filesystem
paths are not a single transaction if interrupted while publishing; use a new
prefix per batch rather than mixing revisions. Output paths must be different
from the saved input paths.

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
- Context: 256–16 MiB output byte budget (an envelope that cannot fit fails),
  1–4096 supplied snapshots with the index input limits, and at most
  1,000 previously ranked rows. 32 KiB is a practical initial context budget.
- Patch and wiki-impact: 256 MiB per input TSV.
- Query, patch and wiki-impact: a result/candidate limit of 1–1000.

The query budget is smaller than the index output budget, so partition a
large index or supply a focused subset of facts together with its original
citations. These conservative limits do not establish a production-scale
whole-wiki indexing strategy.

## Verification

Run `tools/ci/goose-maintainer.sh` after building the five scanners/retrieval/
planner modules. It uses synthetic revisions (Template:Item, Module:Skill,
a gem article and empty CSS) and two synthetic game snapshots. It verifies
exact citation coverage, repeatability, retrieval and a patch witness, and
fail-closed handling of partial, malformed and conflicting inputs. No live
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
