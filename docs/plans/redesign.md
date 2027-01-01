# PyPoE maintenance and parity checks

**Historical design record.** Quantitative line counts, memory use, timings
and snapshot totals from earlier runs depended on local game caches and
archives that are not retained in this checkout. Those unverified numbers
were removed from this document. The sections below keep the design decisions,
invariants and repeatable checks that apply to the current code.

## Shared exports

`pypoe/export` lists resources and optional comparison scopes in a catalog.
A job loads its selected builder on demand. One `DataContext` owns the build,
schema, tables and translation caches during an operation. A nested builder
restores the caller's language and translation rules even if it fails. Use a
new context after changing the game, source, language or build.
`BuilderOptions` holds the selection and `Draft` carries the rendered content
and stable identity into comparison.

Use `FileSystem.get_file(path)` for normal reads. A local GGPK follows the
directories on that path. An indexed file decodes only the needed chunks from
the bundle's own byte range. Use `build_directory()` for an explicit walk.
`GGPKFile.read()` keeps physical header order for archive inspection.

Use `table.one(column, key)` for a required unique result. With deferred
cells, `row.raw(column)` reads the original field even after a foreign key
has resolved. `row[column]` follows the configured relations.

`get_translation()` returns one result. Read `.lines` for text,
`.formatted_values` for amounts, and `.missing` for unmatched inputs. Each
entry in `.matches` keeps its own inputs and selected branch. An unmatched
branch has no output and cannot inherit another line's markers.

For an ordinary resource, implement its builder and declare its capabilities
in `export/catalog.py`. The CLI parser and terminal export menu use that
definition. A new scope with an existing selection method needs one entry in
`SCOPES`. An unfamiliar template or a different identity rule still needs an
explicit site contract and tests.

## Shared table layouts and translation records

`blood/pypoe_blood schema generate schema.json` produces a standalone
candidate. The former Python helper that generated the bundled game modules
into a fresh directory was removed with the Python tree; bundled schema
updates now edit the native schema data directly.

Review and install the schema data together under the Blood package. A group
is `(type, name, ..., optional_metadata)` in disk order. Only consecutive
columns with identical metadata can be grouped. The native generator
regenerates the
installed schemas offline. With a JSON source it replaces the current layouts
and derives historical differences from the installed versions. Never
hand-edit generated offsets. Verify all ordered schema digests and run the
schema and DAT tests before installation.

### Ordered schemas and release checks

Physical fields in the installed layouts keep their order, names, types and
metadata. Derived views such as `Mods.dat` include every slot present in the
client layout and described by the wiki exporter.

The DAT reader requires exact widths unless a low-level caller explicitly sets
`allow_trailing_columns=True`. A loose, unversioned name search can retry the
complete search with the current schema after a legacy width mismatch. Pinned
exports never retry with another generation. Integer null markers apply only
to integers. Relational readers check the key type before resolving a link,
so a boolean cannot select a row by number. Zipped columns must have equal
lengths before the first result is read. Standard and alternate gem quality
vectors are checked separately before any infobox fields are written.

Historical schema edits include their expected column groups. The generator
refuses stale edits even when the new columns have the same size. Handwritten
production code enforces these contracts.

For each new build, review the physical differences first. Create a candidate
with the upstream JSON, run the schema import tests, and compare the candidate
against a pinned client. Check relation targets and representative values
against independent game evidence. Record the bundle index hash and coverage
in the [data audit](wiki-data-audit.md). Only then add the reviewed
`Specification.layout_digest()` and those observations to `_AUDITED` in
`wiki/poe2/catalog.py`. The digest covers ordered physical fields including
references. It detects changes to the reviewed schema. It cannot prove the
original interpretation of the bytes.

## Typed DAT decoding

A table schema owns the lifetime of its decoding plans, one per pointer width.
Readers share immutable offsets, native unpack formats and alias targets.
Rows, file buffers and indexes belong to individual readers. Parquet takes
its column types from the same casts, including pointer targets and padding.

Run the offline wire-format checks with `tools/blood/ci.sh test` (or
`cd blood && ../tools/blood/blood test`). The layout tests encode rows per
installed layout independently of the decoder and exercise both pointer
widths and reader modes, including varied list lengths, null markers and
out-of-bounds counts. These tests establish agreement with the declared
types. They cannot detect an incorrect interpretation shared by the schema
and the reader.

The cache trades initial work and memory for reuse. Dropping the schema
releases the plans. The package uses the standard library's native `struct`
unpacking and needs no additional build tooling.

## Cross-game wiki exports

The former Python cross-game wiki parser architecture was removed with the
Python tree. The native Blood port and the offline maintainer now own the
cross-game joining, visibility rules, translations and export selection for
`POE1` and `POE2`.

- Template builders produce record objects. `key` identifies the source;
  `title` names an article. Set `file_label` only when the local name differs
  (for example, maps omit the series from the filename). Review issues and
  local-only reasons travel with the record, not with the translated title.
- Lua table builders project native rows before the native writer emits a
  module. Table numbers and booleans must retain their types.
- Run `tools/blood/ci.sh test` when adding a paired resource. The native tests
  check the catalog dispatch for both clients, equivalent area rows and the
  distinction between exact and bulk skill failures.
