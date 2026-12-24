# Revision-pinned wiki corpus

The native maintainer corpus is an offline inventory of saved source bytes,
not a crawler or a cache of live page state. It records PoE2Wiki page IDs,
canonical titles, namespaces, revision IDs, content models and SHA-256 of
the exact **decoded main-slot content**. A page's batch ID and zero-based
source ordinal locate that content in a SHA-256-addressed source batch;
the batch digest covers the exact supplied raw bytes (not reserialized JSON).

The site is explicitly declared as `https://www.poe2wiki.net/api.php`.
A saved MediaWiki response does not itself authenticate which server supplied
it. A manifest records this as a declared binding and cannot prove a current
live revision or an edit authorization.

## Inputs

- `CorpusFormat.Api`: saved formatversion=2 MediaWiki `query.pages` array
  with positive `pageid`, exact canonical `title`, numeric `ns`, one
  positive `revid`, and visible `slots.main` content and content model.
  Missing, duplicate, hidden, inconsistent or continued responses are
  rejected. An optional `lastrevid` newer than the pinned revision is kept
  as `observed_latest`; it is not substituted for the captured revision.
- `CorpusFormat.JsonLines`: complete newline-delimited chunks of the
  existing Python wiki audit Snapshot dataclass format, after gzip
  decompression: `page_id`, `namespace`, `title`, `revision`, `model`,
  `text`, `server_time`. A chunk must end with a newline and contain actual
  visible revisions. It cannot certify absence. The Python audit report's
  `snapshot_sha256` hashes the **compressed** archive; it is not the digest
  of decompressed chunks and cannot be used interchangeably.

Limits: 64 MiB per supplied batch, 4 MiB per decoded page, 4,096 batches
and two million pages. Only compact metadata and text labels are retained.
Raw batches can be released immediately after ingestion.

## Coverage and reuse

`corpus_add` validates an entire disjoint batch before mutating the corpus.
A repeat digest, same-page overlap, conflicting page ID/title/revision,
different content for an already-known revision, or wrong declared site
does not silently replace records. A successful new batch invalidates any
previous coverage check.

To declare completeness for particular namespaces, supply a separately
captured, consolidated `query.pages` inventory containing `pageid`, `ns`,
canonical `title`, and `lastrevid`, with explicit complete namespace IDs
and no continuation. A capture batch cannot double as an inventory: its
raw-byte digest must differ and inventory rows must not carry revisions,
slots or content. The caller must have finished collecting the listing;
the offline helper checks unique identities and exact revision correspondence
to captured pages, not whether collection was independent, exhaustive or
chronologically ordered. Missing, stale, ahead, mismatched and unexpected
pages prevent a requested scope being complete. Namespaces not explicitly
listed remain unknown, even when the corpus has many pages from them.
An explicitly complete empty namespace is valid. The manifest hashes the
consolidated inventory and records per-namespace counts; it never
automatically asserts whole-wiki completeness. Captured content models may
be tracked even when the extraction engine cannot understand them.

A prior in-memory corpus constructed from validated raw batches can be used
during a subsequent capture. If the new raw batch digest, byte length and
format exactly match a prior batch, reuse its verified metadata instead of
parsing and hashing every page again. Re-check disjoint page identities in
the new corpus. This API deliberately does not hydrate arbitrary persisted
manifest metadata as trusted evidence: a saved manifest is a report, not a
replacement for validating the underlying raw source.

## Manifest and delta

`corpus_manifest` produces deterministic `maintainer.corpus.v1` JSON:
batches sorted by SHA-256, pages by stable page ID, and verified namespace
scopes by numeric ID. Page references remain content-addressed via the
batch table. Collection order does not change the manifest.

`corpus_delta(before, after)` produces a sorted TSV of observed identity,
revision or content changes, and scope differences:

- `changed`, `revision_only`, `moved`, `moved_changed`: observed
  differences on the same page ID. A revision-only change may reuse content
  extraction but must replace revision provenance.
- `stale`: the later-supplied capture contains an older revision ID.
- `conflict`: the same revision ID is associated with different page IDs,
  or its content/model differs. Do not treat this as an ordinary update.
- `absent_from_before_scope` / `absent_from_after_scope`: observed set
  differences backed by a verified declared inventory for the relevant
  namespace on the named comparison side. These labels identify which
  supplied set lacks a page, **not temporal addition or removal**, even if
  the caller calls the snapshots before and after. A complete inventory
  with historical pins can represent an earlier time than the other
  capture; its `historical` count is preserved. Neither absence establishes
  global deletion or creation. A page may also be outside the supplied scope.
- `newly_observed` / `unobserved`: the other capture lacks the page but
  has no verified complete inventory for the corresponding namespace.

The manifest and delta do not publish anything, run wiki code, infer
runtime behavior, fetch pages, or prove that a saved inventory is current.
