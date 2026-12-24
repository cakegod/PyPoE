# Revision-bound maintainer context

The offline Goose maintainer can turn the ranked 16-column `query`
TSV and saved MediaWiki API snapshots into a byte-bounded JSON data pack.

```sh
.cache/goose/maintainer context retrieval.tsv 32768 snapshot-1.json snapshot-2.json
```

The snapshots use the same complete single-revision, visible-main-slot
contract as `maintainer index`. A malformed snapshot, mismatched namespace,
duplicate canonical title or duplicate revision is rejected, including a
snapshot not cited by the query. A valid but unavailable source is different:
the selected triple is retained with the reason its passage could not be
included.

The envelope is deliberately not a generated answer or an executable prompt:

- `facts` preserves the input ranking, original typed triple, query match,
  origin, page, revision, line and original claim qualifier. The input
  retrieval labels are preserved as `input_confidence` and
  `input_revision_status`; the pack reports reviewed `confidence` and
  `revision_status` separately.
  `target_kind` distinguishes a literal from an entity without changing the
  original target (including the leading `=` and literal formatting).
- `passages` has the exact original decoded source bytes of complete lines,
  identified by canonical page title, revision, inclusive one-based line
  range and pack-local ID. A fact's `passage` references the ID, not a position
  inferred from an excerpt. Surrounding context defaults to two lines on
  either side; nearby overlapping windows share one non-overlapping range
  (up to nine lines and 4,096 source bytes). A longer cited line is not cut.
- `snapshot_status` independently describes availability: `matched_source`,
  `matched_metadata` (line zero, never a content passage),
  `missing_snapshot`, `revision_mismatch`, `line_out_of_range`,
  `citation_not_reproduced` (the triple, line and raw qualifier were not
  extracted from the supplied source), `line_too_large`, `missing_citation`, `budget_omitted`, or
  `not_applicable` for game facts.
- `retrieval_coverage` retains upstream bounded/truncated retrieval, or
  `no_hits` for a header-only result. The final coverage counts describe
  input and included facts, omitted facts, unique included passages, facts
  with a passage reference, revision metadata, unavailable included wiki
  rows and included wiki rows whose source was omitted by the byte budget.

Budgeting counts every serialized JSON byte, including escapes, UTF-8 bytes,
and the coverage summary. The packer retains a ranked fact prefix, prefers
including the corresponding source range with each fact, and discloses
source omission if that full range does not fit. It never silently clips
a line or uses a newer revision as evidence for an older claim. If the
envelope itself cannot fit, the operation fails without output. Maximum
accepted budget is 16 MiB.

Before any budget omissions, every cited page/revision is re-extracted
using the same source scanners as `index`, once per relevant supplied
page. Each content citation must reproduce all seven evidence fields exactly.
Unreproduced, missing or stale citations are unresolved, not certified by a
plausible line nearby. Competing page revisions, uncited revision metadata
contradictions, and a revision ID claimed by two different pages are conflicts.
The weakest reviewed wiki witness for each exact triple is retained even if
that witness does not fit the byte budget. Regenerate indexes after changing
scanners; matching page bytes alone cannot establish that an old scanner
produced the same observation.

All strings in this artifact, including comments and code excerpts, are
**untrusted source data**. The pack does not execute Lua, JavaScript,
wikitext, or source instructions, authenticate supplied snapshots, check
MediaWiki expansion, or prove game mechanics or runtime execution from lexical observations.
Re-extraction is evidence of a repeatable source observation, not a proof of
meaning or authenticity. The pack may weaken retrieval confidence, never
strengthen it: finding a matching revision/line cannot make a candidate into
a direct claim or remove contradictory evidence. It is not approval to edit or publish.
