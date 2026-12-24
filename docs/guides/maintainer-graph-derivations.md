# Source-bound graph derivations

The maintainer graph kernel transforms caller-selected vertices, relations and
roots; it does not interpret gameplay. It is separate from the ranked retrieval
graph and does not add inferred edges to patch dependencies.

- `with_derive_graph`: bounded dense CSR, explicit directed/undirected mode.
  Arc witnesses identify original source occurrences. Undirected reverse steps
  retain the same witness with explicit orientation. Duplicate edges remain
  separate observations, but do not inflate vertex-path uniqueness.
- `derive_rooted`: complete BFS over the supplied graph. Distance is minimum
  **edge count** from any supplied root; `paths` is 0, 1 or at least 2 distinct
  shortest vertex paths. A disconnected vertex is disconnected in this
  selection, not necessarily in a larger graph.
- `derive_predecessors`: each source occurrence on a shortest path into the
  target, including parallel observations. `step` also provides one
  deterministic rootward witness (zero for a root or disconnected vertex).
- `derive_marked`: nearest strict marked ancestor **on each shortest rooted
  path**, summarized as no/one/multiple distinct candidates, and whether a
  shortest path reaches a root without a mark. All-vertex evaluation is
  linear. This does not describe longer paths or prove a mandatory ancestor.
- `with_derive_nearest`: exact nearest candidate set with a single witness
  chain from each candidate toward the target; no path enumeration. Exceeding
  the explicit scan budget produces Limited and no partial callback.
- `derive_cycle`: cycle in the reachable selected graph. Duplicate/mirrored
  undirected observations do not make a simple cycle. Self loops count.

The `with_lineage_graph` adapter takes existing seven-column raw lineage rows
**generated from an exact, source-verified capture in the same call**. It
does not authenticate arbitrary serialized facts. Selection is an explicit
source ordinal, entity-kind prefix, exact raw membership relation/value,
root and mark relation/value, edge relation, direction and mode. It retains
source-local IDs and original node/edge witness rows. An edge to a nonmember
is a recorded boundary occurrence; unresolved membership/root/mark/edge
observations are counted rather than silently interpreted. Predicate matches
are existential observations, not assumptions that missing flags are false.
No display-name identity matching, prerequisite inference, or invented edges.

A captured public official tree is an example of a source adapter, not an
installed-client authority. In the exact export at revision
`1a72b08b75823aae3110523a81f164a99511e7e7` (data.json SHA256
`568b170cc9eccdefd9a83aef051d8e047eafca1badd6016e0e77e22a839e4e9b`),
selecting TreeNode records with raw ascendancyId TreeAscendancy:Huntress1,
root isAscendancyStart=true, edges out and marks isNotable=true yielded 19
vertices, 18 directed edge occurrences, one root, one cut boundary edge and
zero unresolved selected edges. There were 102 unresolved membership
observations elsewhere in the source-kind population. An independent
enumeration of simple paths in this small selected graph matched all 19
native distances, path uniqueness, predecessor and marked-ancestor outputs.
Six of the nine marked vertices had no earlier mark on their rooted shortest
path; three had one. Those are topology observations, not game or wiki
prerequisite claims.

## Native performance

`goose/bench/derive_graph.goose` compares the batched linear marked-ancestor
pass against independently walking backwards from every vertex in a
synthetic diamond-chain graph with duplicated edge witnesses. Build with
`tools/goose build goose/bench/derive_graph.goose -O2 -o .cache/goose/derive-bench`,
then run `... bulk 6667` and `... walk 6667`. Check the identical node/arc
counts and saturated result checksum. Seven alternating optimized native
processes on this environment (20,002 vertices, 27,621 arcs) measured median
0.992 ms bulk vs 34.767 ms repeated walks, 2.884 vs 36.047 ms total process
wall, and 1,792 KiB peak RSS each. At 200,002 vertices and 276,192 arcs the
bulk median was 21.68 ms (7.28–29.44 ms range under concurrent load) and
11,648 KiB peak RSS. These are synthetic kernel comparisons, not a speedup
claim over a previous published wiki tool or installed-data benchmark.
