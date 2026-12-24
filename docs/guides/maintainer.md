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
```

Supply saved MediaWiki `action=query` responses with `formatversion=2`,
`prop=revisions`, `rvslots=main` and revision IDs, main-slot content model and
main-slot content. One visible revision per page, no errors, warnings,
continuations, missing pages or duplicate normalized titles/revision IDs.
Use one wiki site per index; revision IDs are only unique within that wiki.
The command never fetches a network resource. Ordinary wikitext and Lua, CSS
and JavaScript content models are supported for conservative lexical analysis;
unknown models are rejected instead of being described as parsed. Page-name
normalization is limited to known English namespace aliases and ASCII case/
spacing conventions; project/custom namespace aliases require site-specific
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

Query emits a bounded TSV view of neighboring facts/citations. Patch emits a
JSON report of changed game facts and bounded wiki review candidates, applying
the same wiki snapshot on both sides. A static dependency, candidate identity,
unresolved extraction or witness path is not a verified affected article or
proof of what should be changed. Verify the cited revisions and current game
data independently before any edits.

Limits: 1–4096 JSON files, 64 MiB per JSON file, 512 MiB total JSON input,
4 MiB per page, 256 MiB per fact/evidence TSV, 1–1000 query/plan limit,
and query text of 1–4096 bytes. These conservative limits do not establish
a production-scale whole-wiki indexing strategy.

## Verification

Run `tools/ci/goose-maintainer.sh` after building the five scanners/retrieval/
planner modules. It uses synthetic revisions (Template:Item, Module:Skill,
a gem article and empty CSS) and two synthetic game snapshots. It verifies
exact citation coverage, repeatability, retrieval and a patch witness, and
fail-closed handling of partial, malformed and conflicting inputs. No live
wiki content is embedded in the fixture; no wiki access is required.
