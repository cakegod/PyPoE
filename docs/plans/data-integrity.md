# Game data integrity and relationship discovery

Goal: make every exported value traceable to a build, table, row and column (plus list position), test interpretations against the entire available dataset, and surface uncertainty **before** generating wiki updates. Python can do this too. Compact native records and checked readers make repeated exhaustive passes practical without retaining a Python object graph. Measure the actual cost rather than extrapolating from one table.

## Evidence, not just successful lookups

Keep declarations separate from observations. A declared link can pass binary and range checks but still point at the wrong table. Distinguish validated constraints, independently supported interpretations, inferred candidates, ambiguity, contradictory evidence and unresolved inputs. Missing data is not an invalid reference. Never promote an inference into an exporter automatically. Preserve counterexamples and the schema version behind each result.

Validate in layers: record width, pointers, lists and UTF-16; then nulls, enums and uniqueness where declared; then foreign keys and asset coverage; then domain rules such as translation arguments and parallel arrays. Finally compare across builds. When target rows move, match stable identities on both sides and test whether source references track those moves. Unchanged row numbers alone provide little evidence. Distinguish exceptions and unused client data from violations; the client cannot establish server-side behavior.

## Phase 1: offline developer profiler

Follow the [native setup](../../README.md#build-the-experimental-native-cli-linux-x86-64) first (including the codec sources). Run against an unchanged local root, not a cache being updated. No Python or network is needed for the scan.

```bash
out=.cache/goose/integrity
mkdir -p "$out"
tools/goose build goose/bench/dat_profile.goose --offline -o "$out/profile"
"$out/profile" 1 3.30.0.9.2 .cache/pypoe/3.30.0.9.2 > "$out/1.tsv"
"$out/profile" 2 1.0.0.5.3 .cache/pypoe2/1.0.0.5.3 > "$out/2.tsv"
awk -F '\t' '$1=="summary" || ($1=="column" && ($11 || $13))' "$out/1.tsv"
tools/goose-test verify goose/profiling/tests/profiling.goose
```

This is a research tool, not a pass/fail export gate. The first pass opens English/default candidates using normal source precedence, collecting row bounds without retaining decoded tables. The second reopens each successful table, checks its layout and count again, and profiles one physical column at a time. This does **not** fingerprint the bytes between passes. `build` identifies the requested game, patch and layout digest, not a verified content snapshot. Manifest/folder build conflicts are rejected.

Read the tab-separated records by first field. Require successful exit and a final `end` record (opened tables, catalog size); findings do not themselves fail the process.

- `uncatalogued`: DAT path from the bundle directory outside the candidate set, byte size, candidate rows and stride. -1 size means unreadable; -1 rows/stride means no plausible first marker; 0/0 is an empty header. Counts paths, not distinct tables. Not a recursive inventory of loose, localized, hidden or hash-only files. Some files use other formats.
- `table`: name, status (`ok`, `missing`, `unreadable`, `bad_layout`), selected path, rows (-1 if unavailable). Missing means no candidate found, not necessarily a missing bundle or an error in the game.
- `column`: table, name, encoding, link status, target, non-null values, nulls, distinct non-null values, empty lists, malformed reads, checked references, unmatched references, first unmatched row, element, integer value (-1 for text), target row count. Appended: target key name, offset, maximum frequency of one value, integer min/max, zero count, minus-one count, empty string count, count of 32-bit integers whose bits encode normal float32 values. Integer statistics exclude floats and strings; ignore zero placeholders for inapplicable or empty ranges. Distinct = 1 means constant among non-nulls. Locations are zero-based, scalar element 0; -1 denotes absent location/bound. The invalid count disambiguates a raw -1 value. Lists count individual elements. Distinct keys use validated UTF-16 content, the first reference word or the scalar bytes (floats are bitwise). Null markers follow the existing reader. A broken list counts one malformed read, not an invented number of elements.
- `row` and `offset` check the raw integer minus the declared origin against row bounds. `named` looks up exact text or integer keys, including empty strings. Named targets are reopened on demand; missing, malformed or non-unique target indexes are `unavailable`, not a set of invalid links. `unbound` means reference encoding without a target. `none` has no link. In-range does not establish semantic correctness.
- `summary`: label/value pairs over opened tables. `unknown` is the literal `Unknown` prefix, not every uncertain meaning. `cells` counts row × column slots, `elements` includes readable null list elements, `declared` counts columns with a target. Distinct counts remain per column, not global.
