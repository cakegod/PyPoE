# 01: Export one verified local PoE 2 item

**What to build:** Let a maintainer produce wikitext for an ordinary base item from an explicit local directory for the existing PoE 2 build. Establish the build and schema checks that the other maintainer exports will use.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] A maintainer can export one known base item from the existing build and identify the input build or verified game-data identity, schema hash, and exporter revision.
- [ ] The export checks required tables, references, and representative field values, and the result passes a focused check against the target wiki template.
- [ ] A wrong game, missing required data, or mismatched schema fails with useful diagnostics and no network fallback. A layout that decodes but fails field checks is not treated as verified.
- [ ] Schema refresh uses explicit pinned input as a maintainer operation. Item export never fetches a schema or changes game files.
