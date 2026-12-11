# Data model and architecture review

Scope: `fix/survey` at `a8fbe021` plus `bba68999` (the import fix; no model
change). Read-only; §2.12 and step 1 are fixed in `5782cf98`; the rest is a snapshot.

The job, in the owner's words: turn a PoE 2 extract into correct wiki pages as
easily and freshly as poe2db, and be fast, light on memory and easy to keep.
The owner's run is about 27,900 pages in 119 s and 5.1 GB peak. The recorded
0.5.5.10 run is 27,495 pages, 116.1 s, 5,172.1 MB (`poe2-performance.md`). On
this sandbox's table cache the same `all --wiki-dry-run` gives 12,516 pages and
1,735.7 MB: `mods` aborts at 1,500 of 16,911 pages (§2.12) and the cache has no
gameplay bundles. The item builder alone is 1,627 pages, 50.7 s, 1,427.5 MB.

## 1. What the model is now

The path is bundle index → storage → DAT reader → relational reader → builder →
page model → renderer/publisher → CLI; each stage owns the next input, and most
stages copy it.

| Entity | Where | Owns | Lifetime | Copies |
| --- | --- | --- | --- | --- |
| `Index`, `Bundle`, `BundleRecord`, `FileRecord`, `FileSystem` | `storage/bundle.py:478`, `:97`, `:223`; `storage/filesystem.py` | Four parallel index columns; a dict of bundle records (`:483`); compressed and decoded chunks (`:168`, `:187`); bundle contents (`:249`); root and optional GGPK | File system | `extract` slices a new `bytes`; `decompress` joins all chunks and keeps the payload; `get_file` returns bytes |
| `DatReader`, `DatRecord`, `DatValue`, `IndexResult`, `ColumnInfo` | `formats/dat.py:697`, `:529`, `:191`, `:632`, `:154` | File name, schema, `table_data` (list of rows), column metadata; a row's cells plus parent and row id; a six-slot cell wrapper; a list wrapper for unique lookups; a string-keyed column dict | Reader keeps rows for the run | Every row is a new list; every cell a new Python object; the raw file is dropped after `read` (`:1113`) |
| `Specification`, `TableSpec`, `Field`, `VirtualField` | `schemas/fields.py:247`, `:390`, `:530`, `:707` | Tables, columns, FK targets, enums, virtual fields | Process (module import) | None; built once |
| `RelationalReader` | `dat.py:1304` | Loaded-table dict, specification, language, relation filter | One `DataContext` | Rewrites every FK cell to a row reference (`:1503`, `:1524`); the raw key is lost |
| `DataContext` | `wiki/poe2/parser.py:689` | Base path, language, and cached `specification`, `file_system`, `rr`, quantifiers, translation caches, `ot`, `it`, `custom`, `keywords` | One CLI invocation | One shared instance per `all` run |
| `BaseParser` and builders | `parser.py:763`, `items.py`, `mods.py`, `passives.py` | Reader and translation handles; per-page infobox | One builder | A new infobox dict per page |
| `WikiCondition`, `PageResult`, `PageCandidate`, `ExporterResult` | `parser.py:1162`; `page.py` | Page data, builder options, render handler; title, candidates, output path; list of pages | One page; one builder chunk | `render` copies the mapping to merge template fields; `add_result` normalizes candidates |
| `ExporterHandler`, `WikiHandler`, `AllCommandHandler` | `publisher.py:429`, `:348`; `batch.py:215` | Open/build/output/publish; site, queues, locks; builder list, shared context, counts | One command | Re-parses builder argv (`batch.py:249`) |
| CLI, Lua | `cli/export.py`; `wiki/poe2/lua.py` | Parser tree, `builder_command`, config; row-to-Lua text | One process; one builder | Builds every subparser per invocation; formats per row |

Ownership: `DataContext` owns the store, schema and reader for one run; a
builder owns its options and page; the page owns its infobox until publish.

## 2. Where the shape fights the job

**2.1 One row costs a whole table, and one table costs its closure.**
`DatReader.read` (`dat.py:1113`) parses every row (`:1141-1158`);
`RelationalReader.get_file` (`:1429`) loads every table named by a key column
(`:1481`) and rewrites every row. Reading `BaseItemTypes` loads 51 tables and
RSS goes from 432 MB to 875 MB, for a page that needs one item and a few fields.

**2.2 The join is eager and destructive.** `get_file` calls
`self[spec_row_key]` (`:1481`) whether or not a row has a value, then assigns
`reader.table_data[i][index] = vf(...)` for every row (`:1503`, `:1524`). The raw
key is gone; the only opt-out is a per-table allow-list (`relation_columns`,
`dat.py:1317-1321`). Enum mapping rewrites cells too (`:1517-1525`), all in one
lifetime.

**2.3 Rows are boxed cells in per-row lists.** `DatRecord` is a `list`
(`dat.py:529`); `_process_row` builds one Python object per cell. Measured:
`BaseItemTypes` 5,496 × 34 = 187k cells; `ItemVisualIdentity` 17,269 × 90 =
1,554k; `GrantedEffectsPerLevel` 34,302 × 23 = 789k; `Mods` 16,911 × 81 = 1,370k.
There are no columns and no projection: a page reads a few dozen fields, every
row decodes all of them.

**2.4 The hot access is a string-key dict lookup.** `DatRecord.__getitem__`
(`dat.py:556`) does a column-dict lookup and a virtual-field branch.
`apply_simple_column_map` (`wikitext.py:73`) does `list_object[k]` per mapped
field per page. The recorded profile has 17.2M `DatReader.__getitem__` calls,
12.8M `DatRecord.__init__` and 8.7M `_cast_from_spec` (`poe2-performance.md`).

**2.5 Per-page work is rebuilt.** `items._process_base_item_type`
(`items.py:2059`) creates a new `ITFile` and reads the inherited `.it` for every
item (`:2081-2085`), then merges it. `items._export` builds a `Name` index
(`:2207`) after the reader already built indexes for every unique column.
`TagHandler.__init__` rebuilt `BaseItemTypes.Name` and `Words.Text` 2,724 times
(recorded); name-conflict handling scans an index per item.

**2.6 Every unique column gets an index.** `DataContext` passes
`auto_build_index=True` (`parser.py:714`), so `DatReader.read` builds every
unique index (`dat.py:1159`); the recorded profile spends 13.1 s in
`build_index` (`dat.py:846`), much on unread columns.

**2.7 Bundle payloads and chunks are never evicted.** `Index` keeps every
`BundleRecord` (`bundle.py:483`); each keeps `contents` (`:249`); `Bundle.extract`
caches decoded chunks (`:168-186`), and `get_file` reads with `decompress=False`
(`filesystem.py:120`). No cache is bounded, so the 460 MB index and the chunks
stay for the run.

**2.8 The two cell shapes leak.** The wiki reads with `use_dat_value=False`
(`parser.py:714`), the right fast path, but `DatReader` defaults to `True`
(`dat.py:762`) and `DatValue` is a six-slot object per cell (`:191`). `DatRecord`
and `IndexResult` support both shapes, so `DatRecord.__getitem__` branches and
every caller must know which shape it has.

**2.9 The reader knows the schema and the language.** `RelationalReader` holds
the specification, defaults to the PoE 1 `stable.specification` and decodes
enums and missing relations (`dat.py:1304-1370`, `:1470-1525`). `FileSystem` is
clean: it knows bundles, not tables. File decode, schema interpretation and the
relational join are fused, so none can be tested or replaced alone.

**2.10 Core concepts are bare strings or ints.** A table is
`"BaseItemTypes.dat64"`; a column is `"Name"`; a template field is
`"implicit1_text"`; a page is a title string; an enum is `"MOD_DOMAIN"`; a
language is `"English"`. `ColumnInfo` is a `TypedDict` indexed by string
(`dat.py:154`); `Field.type` is a magic string parsed into a cast on every reader
init (`_cast_from_spec`, `:963`). Nothing stops a column from the wrong table.

**2.11 Errors are not modelled.** A missing table raises `FileNotFoundError`; a
missing bundle raises `OSError` (`filesystem.py:127`); a bad schema raises
`SpecificationError`; a missing FK or translation is a warning. `items._export`
(`items.py:2249`) and `batch.run` (`batch.py:283`) catch `Exception`; nothing
distinguishes "absent from this patch" from "wrong path" or "not fetched".

**2.12 A marker is modelled as text, and it kills a builder.** `custom_hidden`
is a `STRING` quantifier whose handler returns `True`
(`translations.py:3052-3056`). `TranslationString.get_strings` now requires
every string handler to return `str` (`:1222-1223`), so `mods` dies with
`TypeError: Translation quantifier 'custom_hidden' did not return text` after
1,500 of 16,911 pages. It is a marker in `extra_strings`, rendered as "(Hidden)" (`parser.py:1009-1010`).
The strict check came in `0927b5c1`, after the recorded 116.1 s run.

**2.13 Hidden shared state.** `_ACTIVE_DATA_CONTEXT` is a `ContextVar`
(`parser.py:71`) set by `use_data_context` (`:754`); `_keywords_for_root` is an
`lru_cache` (`:2189`); `batch.run` changes global `core.quiet` (`:224`) and
re-parses builder argv (`:249`); `config` is global. Caches outlive builders.

**2.14 The page model holds the data until publish.** `WikiCondition` stores the
whole infobox and builder options (`parser.py:1162-1181`); `ExporterResult` is a
page list, and chunking (`batch.py:265-283`) bounds it only in `all`.

**2.15 Seams are in the wrong place.** Builders produce wiki text:
`WikiCondition._get_text` calls `format_result_rows` (`parser.py:1225`),
`format_template` lives in `wikitext.py:104`, and `mods._export` calls
`parser.process_keywords` (`:250`). The CLI re-parses builder argv
(`batch.py:249`).

## 3. What the target model should be

**`BundleStore`** (storage). Owns the index and bundle bytes. `read(path)`
returns a `memoryview` when a chunk is decoded, else bytes; a bounded cache
evicts chunks and payloads, never the index. Errors: `NotInIndex`, `NotFetched`.

**`TableSchema` and `Catalog`** (spec). An immutable schema: table id, row width,
columns as `(ColumnId, kind, target TableId | None, enum type)`. `Catalog` maps
`TableId` to schema, resolves FK targets once, and knows table names. The schema
is `schemas/poe2.py` from `load()`; the catalog is its resolved view. Lifetime:
process.

**`Table` and `Row`** (dat). A table is a name, a schema, a row count and column
storage (offsets into raw bytes, or a typed array per column). A `Row` is
`(table_id, row_id)`; `table.cell(row, ColumnId)` decodes on demand, and
`TableView.project(columns)` decodes only what a page reads. No per-row list, no
eager FK rewrite, no `DatValue`. A row does not own its table.

**`Relations`** (join). `resolve(table, column, key) -> Row | None`, with a
lazily built index per `(table, column)`. The reader never rewrites rows;
builders ask when a page needs a relation. A missing key is a typed
`MissingKey(table, column, key)`, not a warning.

**`Page`, `Template`, `LuaModule`** (wiki). A page is a title, an ordered
`FieldId` to value mapping, and an optional body. Builders return pages;
`Renderer` turns one into wikitext or Lua. No builder formats wikitext, and the
publisher never sees a `DatRecord`.

Errors: one `DataError` base with `MissingBundle(path)`, `MissingTable(table)`,
`SchemaMismatch(table, expected, actual)`, `MissingKey(table, column, key)` and
`RenderError(page, cause)`; warnings remain only where output is correct.
Ownership: store, catalog and table cache live for the process (cache bounded
by bytes); a page is per page; a builder owns only its options and `TableView`.

What stays: compact index arrays and open addressing, lazy chunk decode,
`IndexResult`, `use_dat_value=False` as the only cell shape, the builder
registry, chunking, offline dry run and copy-forward. What goes: `DatValue`, FK
cell rewriting, schema and language on the reader, per-row lists, `ColumnInfo`
string indexing, global quiet/context.

## 4. The move, in order

Each step is shippable and separately testable; compare rendered output where a
step changes the data path.

1. **Fix the `custom_hidden` marker/text split.** Make it a marker; add a
   regression test for the failed mod page. Buy: 15,411 missing pages and a true
   baseline. Risk: low. First, or later measurements are wrong.
2. **Typed ids and projection.** Add `TableId`, `ColumnId`, `FieldId`; let
   builders declare columns; decode only those; replace `ColumnInfo` with a
   value and `DatValue` with one cell shape. Buy: the biggest per-page saving
   (`Mods` 81, `ItemVisualIdentity` 90, `PassiveSkills` 70) and one less branch
   per access. Risk: medium (aliases, virtual fields, GUI tools). Before 3.
3. **Lazy row windows.** A `TableView` over row ids; `select_indexed_rows` and
   the item/mod/passive loops read one row at a time. Buy: memory proportional
   to the chunk. Risk: medium; keep a `DatRecord` shim. Depends on 2.
4. **Bound the bundle cache.** Evict decoded chunks and payloads; keep the
   index. Buy: lower peak; repeated runs stop growing. Risk: low. Independent.
5. **Move relations out of the reader.** Drop automatic FK resolution; use
   `Relations.resolve` where a page needs it. Buy: `BaseItemTypes` stops loading
   51 tables; the access cost (443 MB) drops to the table itself. Risk: medium-high;
   find every join site. Depends on 3.
6. **Split page values from rendering.** Builders return `Page`/`Template`; one
   `Renderer` formats wikitext and Lua. Buy: pages testable without wiki text;
   smaller page objects. Risk: medium; every builder. After 1.
7. **Typed errors, no broad catches.** Distinguish `MissingBundle`,
   `MissingTable`, `MissingKey`; remove `except Exception` from
   `items._export` and `batch.run`. Buy: visible, scoped failures. Risk: low.
   Independent.

Order: 1 → 2 → 3 → 5; 6 after 1; 4 and 7 independent. Steps 2 and 3 change the
speed and memory curve; the rest make the change safe to keep.

## 5. Where the design is already sound

- The index is four parallel arrays with open addressing (`bundle.py:478-520`),
  compact and fast.
- Chunks decode on demand (`bundle.py:168`), not with the whole bundle.
- The wiki turns off `DatValue` (`parser.py:714`), avoiding the worst cell cost.
- `IndexResult` normalizes unique and non-unique lookups at one boundary.
- Builders are a fixed registry with chunks (`batch.py:215-283`), so `all`
  streams pages instead of holding all 27,900.
- The dry run is offline and cannot write (`publisher.py:348-365`).
- `find_table` tries known suffixes in a fixed order (`table_paths.py:51`), so a
  patch rename has one place to change.
- The keyword reader reads one table (`parser.py:2182-2187`): the right shape
  for a single-purpose reader.
- Copy-forward merges template fields (`WikiCondition.render`), so an update is
  a merge, not a rewrite.
- The schema is code, so a missing field fails at import, not at runtime.

## 6. How this compares

Arrow and Parquet store columns, not rows, and read a column by offset without
copying the rest; they push projection and filters into the reader. This tree
stores rows as lists and decodes every column. The fix is projection and views,
not a new file format.

serde decodes into a typed schema and returns typed errors. This tree has a
schema (`Field`, `Field.type`) but resolves it at runtime into strings and turns
data errors into warnings or broad catches. The fix is typed ids and typed
errors, not a new decoder.

Rust PoE DAT viewers parse a table into typed columns once, read a row by index,
and keep joins as a separate lookup. This tree fuses the join into the read and
rewrites rows, which is why one access pulls 51 tables and 875 MB.

## Five biggest problems

1. One row costs a whole table and its 51-table relational closure.
2. Every cell is a boxed object in a per-row list; there are no columns and no
   projection.
3. The join is eager and destructive, and the reader owns schema, language and
   relation policy.
4. Per-page work repeats: base `.it` reads, index builds, tag-handler setup and
   name-conflict scans.
5. Concepts and errors are untyped; a marker registered as a string
   (`custom_hidden`) kills `mods`, and globals carry run state.

First step: fix the `custom_hidden` marker/text split and add the failed mod page
as a regression test, so the next full run measures all 27,900 pages and the
model work starts from a true baseline.
