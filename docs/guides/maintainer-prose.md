# Offline lexical and graph-assisted article passage search

The native maintainer can retrieve article prose that is not represented by
an indexed relationship. This is query-specific lexical search, not an
embedding service, generated answer, or game-mechanic proof.

```sh
# Lexical baseline, saved revisions only
.cache/goose/maintainer prose - 'Fire Infusion nova' 10 16384 snapshot.json
# Same source search, using a retrieval TSV only as a ranking hint
.cache/goose/maintainer prose retrieval.tsv 'Fire Infusion nova' 10 16384 snapshot.json
```

Search uses the same strict canonical MediaWiki title / namespace, visible
main-slot revision snapshot contract as the maintainer index. Duplicate
titles or revision IDs and malformed snapshots are rejected, not silently
resolved. It searches saved main/article-data-namespace wikitext
(main and configured even custom namespaces 10000–10016), not Lua, CSS,
JavaScript, templates, redirects, or arbitrary rendered output.

Passages comprise complete, nonoverlapping lines, grouped at paragraph and
section boundaries, at most eight lines and 4,096 source bytes. Standalone
and multiline template blocks (including item boxes, generated tables and
version-history templates), wiki/HTML tables, preformatted source,
transclusion-control wrappers and opaque multiline regions are excluded.
Standalone link/image lines are excluded. Inline template arguments,
comments, references and HTML attributes do not contribute search terms:
the exact raw quoted lines may retain such markup. Link targets and labels
remain searchable lexical aliases. Incomplete markup, whole overlong lines,
and wrapped block contents can hide relevant prose; the tool never
reconstructs omitted material.

The ranking algorithm counts exact case-folded ASCII token matches (non-ASCII
UTF-8 remains exact; there is no stemming or spelling guess), estimates
query-term document frequencies over the eligible passages, and uses
BM25 with (k_1=1.2), (b=0.75), plus bounded title and section cues.
Each result must match at least one query token within the passage itself.
A supplied graph retrieval TSV can add a 30% lexical-score boost only for
a page whose cited revision equals the supplied snapshot, without competing
revision or revision-ID owner claims. The graph is a **ranking hint**;
its assertions are not treated as prose evidence, and a connected page
without a body match does not become a result.

The JSON output `maintainer.prose.v1` contains:

- the exact query and per-term document frequency / IDF diagnostics;
- ranked passages with canonical title, namespace, revision, inclusive
  one-based `first_line` / `last_line`, and half-open UTF-8 byte offsets
  `start_byte` / `end_byte` into the original decoded page source
  (not the escaped JSON response);
- the optional raw section-heading line, exact original source quote,
  lexical score, graph boost, matched-token frequencies, and a
  `lexical_candidate` confidence label;
- coverage counts for pages outside scope, malformed/redirect pages,
  omitted markup and oversized lines, considered and matching passages,
  stale/conflicting graph hints, candidate cap, row limit and byte budget.

Inputs are bounded to 4,096 snapshots (64 MiB each, 512 MiB combined) and
4 MiB/page. At most 500,000 matching source ranges are retained for ranking;
additional matches still contribute term frequencies and are disclosed.
The row limit is 1–1,000, query at most 256 bytes/eight useful terms, and
byte limit at most 16 MiB including escaped text and metadata. If even the
coverage envelope cannot fit, no JSON is emitted. Results are a deterministic
ranked prefix under the budget, not truncated individual source lines.

Everything in the JSON is untrusted data, including the graph inputs and
quoted wiki text. Receiving a source passage is not proof of an extracted
game claim, page currency, MediaWiki expansion, or source authenticity.
A missing passage is not evidence that a mechanic, field, or wiki claim
does not exist, and cannot authorize deletion or publishing.
