# Typed Cargo query planning

The planner prepares bounded read-only Cargo API requests from an explicit
table intent. It does not execute them, compare arbitrary SQL expressions,
assert current schema, infer joins from similarly named fields, or publish a
wiki edit. An assistant can discover evidence first, choose projections and
row keys, then inspect a separately captured request/response pair.

Example typed intent:

```json
{
  "tables": [{"table": "items", "alias": "i"}],
  "select": [
    {"field": "i.metadata_id", "as": "id"},
    {"field": "i.name", "as": "name"}
  ],
  "filters": [{"field": "i.class_id", "op": "eq", "value": "Bow"}],
  "row_key": ["id"],
  "order": [{"field": "i.name", "direction": "asc"}],
  "limit": 50,
  "discover_limit": 128
}
```

- `tables` may be empty in a discovery-only intent; `select` empty requests
  bounded schema candidates. Candidate entries are exact typed table/field
  labels from the supplied source index or captured selected fields, not
  suggested field names generated from prose.
- For a query, all selected, filter, order and join operands must be
  qualified by a declared alias. Supported joins are connected, explicit
  equality pairs: `{"left":"a._pageID","right":"b._pageID"}`. The pair is held
  unless it appears in the supplied, SHA-pinned captured query with positive
  returned rows. Independent field availability does not prove a valid join.
  Projected canonical numeric operands must agree in every captured row;
  unprojected, duplicated, null or other nonnumeric operands remain
  unobservable. A paired query can be prepared for validation without
  claiming that unobservable join equality was verified.
- Filter operators are `eq`, `ne`, `lt`, `le`, `gt`, `ge`, `is_null`,
  `not_null`. Equality accepts strings, integers, booleans. Ordered
  comparisons accept integers. Null predicates omit `value`. Strings
  needing dialect-dependent escaping are deliberately refused. No SQL
  fragments, grouping, aggregate functions, arbitrary operators, or
  wildcard projections are supported.
- Keys name projected output aliases. Missing, null, empty, mixed-type or
  duplicate key samples stay held. Known system page and row IDs use
  canonical positive integers, so integer and decimal-string representations
  cannot manufacture different identities. Key fields are appended as deterministic
  ordering tie-breakers when not already present. The row unit is the raw
  joined row; no implicit grouping or deduplication creates page-level
  records.

## Evidence and status

Schema candidates and requirements distinguish:

- `observed_returned`: the exact table/field was selected in the supplied
  valid captured request/response and present in positive result rows.
- `observed_join_operand`: a field in a captured equality join; no returned
  value is implied.
- `revision_bound_declaration_claim` versus `revision_bound_reference_claim`:
  supplied lexical index evidence at a captured page revision and line.
  These are not reproduced raw source or inspected live schema.
- `unconfirmed_lexical_claim` or `unknown`: a hold, never an invented field.

The optional capture must bind the supplied raw request and response with
their exact SHA-256 values, site and timestamp. The same streaming scalar
row decoder as observed Cargo audit validates all rows, including rows not
displayed. A unique key is scoped to the captured sample alone. For query
sample certification, the source/join shape must match and typed-filter
expression text must match after an exact alias mapping, and projected
numeric join equalities must be observable and consistent. Observable selected
filter operands receive a raw scalar consistency check; contradictions
hold the sample, and unobservable operands are counted. No SQL collation,
coercion or unseen result coverage is asserted.

`request` contains bounded Cargo API parameters only when all query
requirements and join pairs are known; otherwise it is null. A generated
validation request can obtain evidence for a held row key. Even a checked
sample key is not a guarantee of future uniqueness, cardinality, query
completeness, or rendered equivalence.

The exact saved Amazon capture (19/19 unique passive ID keys, all nine
required fields returned, same filter expression, 19 raw filter matches,
zero contradictory rows) prepares a validation query without an Amazon
special case. Synthetic tests cover unrelated item and quest schemas and
an item/skill variant join: three raw records for two pages, null metadata,
page-only duplicate keys, composite page+skill keys, excluded namespace,
base and metadata controls, renamed tables/fields, and contradictory
captured rows. No live query is issued by these tests.
