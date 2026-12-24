# Source-bound maintenance tasks

Use one `maintenance-task SPEC.json` for repeated table maintenance instead of
joining individual row names or treating a search result as proof. It combines
explicit table contracts, source replay, scoped identities, captured Cargo
observations and optional rooted topology, dependency discovery, typed relation
paths and a read-only query plan. The result is a review packet, not an edit.

Supply the table revision and its raw capture digest. A table contract describes
an explicit row key or a row-producing template and its argument/lookup slots.
Candidate wikitext is optional; the command checks its authored cells, ordering
and declared projection equivalence. The renderer is not executed. The agent
must choose the semantic relationships and intended columns, not invent missing
values or derive a page title from a display label.

## Task specification

Only `table` and `byte_limit` are required. The table request is the same JSON
used by `table-review`. Paths refer to local, already saved artifacts.

```json
{
  "table": {
    "snapshot": "/captures/pages.json",
    "request": "/work/table-request.json",
    "limit": 100,
    "byte_limit": 262144
  },
  "source_spec": "/captures/source-spec.json",
  "wiki_scope": "wiki",
  "cargo": {
    "scope": "cargo",
    "artifact": "captured-rows",
    "capture": "/captures/cargo-capture.json",
    "request": "/captures/cargo-request.json",
    "response": "/captures/cargo-response.json",
    "key_kind": "Recipe",
    "key_field": "r.recipe_id",
    "columns": [{"column": "Amount", "field": "r.amount"}]
  },
  "identity_limit": 100,
  "byte_limit": 1048576
}
```

All source-spec batches require an exact SHA-256 pin. A shared captured
revision must have consistent title, content, namespace, model and positive
page ID. Role scopes must be distinct. The Cargo request must project the
declared qualified ID and bound fields; arbitrary aliases or display labels
are not identities. Contradictory projected numeric joins reject; unknown or
duplicate/null keys stay unresolved. Unique Wiki/Cargo identity claims with
conflicting PageId owners hold affected Cargo cells.

Optional task objects:

- `official`: scope, artifact, capture, data, key_kind, selector, label_relation,
  columns. Selector specifies exact source ordinal, node kind, membership
  relation/value, root and mark relation/value, edge, directed/undirected mode
  and optional reverse. A column's mode is `predecessor` or `nearest_mark`,
  render is `literal` (byte compare) or `link_label` (compare literal
  display label only), and `empty` is an explicit authored empty marker.
  The official JSON is reprojected from its pinned raw bytes. An ambiguous
  candidate ID, unreachable node, unresolved selected graph observation or
  competing marked/unmarked path is held. A unique candidate has a
  representative route, saturated shortest-path count and source coordinates;
  no gameplay-prerequisite equivalence is inferred.
- `cargo.edge_field` and paired `cargo.root_field`, `root_true`, `root_false`:
  compare explicitly declared observations to selected topology. Unknown
  markers remain unknown; only comparable undirected edge pairs are counted.
  Boundary and unobservable rows remain separate, not deletions or
  authoritative missing edges.
- `dependencies`: requests path, depth (0–6), page_limit (1–100), byte_limit.
  Request array contains exact entity/intent; optional paired first_line,
  last_line, revision and content_sha256 bind a narrower region. Selectively
  report literal and candidate-literal frontier, holds and omitted work.
- `retrieval`: game_facts, wiki_facts, evidence, requests, rows, byte_limit.
  Uses pinned saved API source snapshots (up to 64 MiB total). Relation
  requirements have name, typed anchor, steps (up to six) and limit.
  Each step has relation and optional direction (out/in/either), target
  exact typed ID or literal, origin (any/game/wiki), verified_direct.
  A direct-required step checks indexed provenance; final source replay may
  still downgrade it. Retained paths carry exact matched-source passages,
  confidence and revision status; whole paths are omitted rather than split
  at row or byte limits. One representative per terminal fact, not every
  possible route and not a semantic/LLM planner.
- `cargo_plan`: intent, wiki_facts, evidence. Prepares a constrained query
  request and checks the already captured sample's declared shape, projection,
  filters and key. Distinguishes raw joined rows from page-level identities;
  duplicate/null keys, unobservable joins or unsupported expressions are not
  certified. Never executes SQL or an API request.

The top-level packet is bounded (4 KiB–16 MiB); oversized or invalid input
fails without stdout, while individually bounded reports disclose omissions.
All observations are source-local, not claims about the current game, all wiki
pages, or future query results. No publishing is authorized.

## Standalone commands

```text
maintenance-task SPEC_JSON
table-review SNAPSHOT_JSON REQUEST_JSON LIMIT BYTE_LIMIT
identity-join SPEC_JSON
task-retrieve GAME_FACTS WIKI_FACTS EVIDENCE REQUESTS_JSON ROW_BUDGET BYTE_BUDGET [API_JSON...]
dependency-plan SOURCE_SPEC_OR_DASH REQUESTS_JSON DEPTH PAGE_LIMIT BYTE_LIMIT
cargo-plan CORPUS_SPEC WIKI_FACTS EVIDENCE INTENT_JSON [CAPTURE_JSON REQUEST_JSON RESPONSE_JSON]
```

An identity-join spec has sources, typed keys, scopes, limit and byte_limit.
Source kinds are wiki (source_spec), official_tree (artifact, capture, data,
key_kind, optional map), and cargo (artifact, capture, request, response,
key_kind, key_field), each with an explicit scope. Distinct scopes are not
merged. Owner comparison distinguishes agreement, conflict, unavailable and
distinct namespaces.

## Validation

Run `tools/ci/goose-maintainer-task-eval.sh MAINTAINER_BINARY FRESH_OUTPUT_DIR
[SAVED_AMAZON_CAPTURE_DIR]`. The checked-in synthetic holdouts cover a
multi-table join with nullable identity and three raw rows across two pages,
its renamed schema, and an ambiguous source graph with incomplete observations.
The optional exact saved Amazon capture uses the prior independent reviewed
coordinates and pins; it is not included in the repository. It checks all nine
authored rows, three topology review candidates, 19 exact IDs, 18 graph edges,
the observed root discrepancy, conditional migration and one four-step source
route. No retrieval or rendering quality claim beyond these fixtures follows
from the acceptance gate.

Manual work remains: decide the intended row/column semantics, acquire missing
sources and query captures via the read-only acquisition workflow, validate
dynamic renderer behavior, and judge proposed source discrepancies. Existing
`query`, `investigate` and source-lineage tools remain available.
