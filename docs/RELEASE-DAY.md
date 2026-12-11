# Release-day notes

## 1.0.0.1 known gaps

These gaps are accepted for the 1.0.0.1 release. They are recorded here so the
next patch starts from a decision, not a surprise.

### No standalone class pages

The export has 27 ascendancy pages, but no pages for the character classes
themselves (for example Huntress or Druid). There is no class page builder. The
ascendancy pages name their class in prose, but they are not a replacement for
a class page.

Decision: ship the 1.0.0.1 export without class pages. Do not add a class page
builder in this release.

### Unique pages come from a snapshot, not the extract

The 1.0.0.1 extract has no unique-to-mod mapping. Unique pages are rendered
from the committed poe2db snapshot, so the extract cannot confirm their mods.
The snapshot also does not contain every 1.0 unique; for example,
Conqueror's Demand has affinity modifier pages but no unique item page.

Decision: keep the snapshot-backed pages and state the limit. Do not fill a
missing unique from an outside source.
