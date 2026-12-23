# Game data integrity and relationship discovery

Goal: make every exported value traceable to a build, table, row and column (plus list position), test interpretations against the entire available dataset, and surface uncertainty **before** generating wiki updates. Python can do this too. Compact native records and checked readers make repeated exhaustive passes practical without retaining a Python object graph. Measure the actual cost rather than extrapolating from one table.

## Evidence, not just successful lookups

Keep declarations separate from observations. A declared link can pass binary and range checks but still point at the wrong table. Distinguish validated constraints, independently supported interpretations, inferred candidates, ambiguity, contradictory evidence and unresolved inputs. Missing data is not an invalid reference. Never promote an inference into an exporter automatically. Preserve counterexamples and the schema version behind each result.

Validate in layers: record width, pointers, lists and UTF-16; then nulls, enums and uniqueness where declared; then foreign keys and asset coverage; then domain rules such as translation arguments and parallel arrays. Finally compare across builds. When target rows move, match stable identities on both sides and test whether source references track those moves. Unchanged row numbers alone provide little evidence. Distinguish exceptions and unused client data from violations; the client cannot establish server-side behavior.

## Delivery phases

1. **Profile both games offline.** Inventory the catalog and available DATs, missing/unreadable inputs and layout mismatches. Measure records, physical columns, unknown names, list elements, null markers, distinct values, declared links, missing targets and out-of-range references. Report the scope, runtime, peak RSS and a storage estimate, not a completeness certificate. Use native fixtures and real builds. No network or publishing.
2. **Build the graph.** Index only declared and understood relationships. Preserve source, column, list position and destination, including reverse traversal. Use compact identifiers sized from phase 1; measure actual index bytes, build time, peak RSS and forward/reverse latency against equivalent Python work. Verify round trips, duplicate links, nulls and consistency before adding incremental reuse. Expose `references` and impact queries.
3. **Evaluate discovery.** Hide known links, prune candidates by type and distributions and test historical movement on held-out builds. Measure top-one/top-k accuracy, false positives and abstention. Report evidence and contradictions, not invented probabilities. Require review of schema changes.
4. **Integrate validation.** Provide inspection, cross-version reports and opt-in preflight checks for exports. Trace issues through reverse links to affected entities and wiki drafts. Block only established, required invariants; show unresolved coverage and warnings separately. Keep publication human-approved.

This complements the [client inventory](complete-client-export.md) and [wiki workflow](wiki-updates.md); neither a complete archive nor schema inference is a prerequisite for profiling accessible records.
