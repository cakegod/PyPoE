# PoE2Wiki recovery, 16 December 2026 UTC

**Historical live-wiki record.** The `1.0.0.4.3` client cache, wiki revisions,
snapshots and live query results from this pass are not retained in this
checkout. Counts and revision observations from that run cannot be reproduced
here and were removed from this record.

The pass covered English PoE 2 wiki pages while rechecking the client build
and current wiki revisions. The approved live changes were limited to Liquid
Emotion item descriptions and tag additions. No rune article, modifier, other
module or asset was changed, and no purge was requested.

## Saved and verified

- Liquid Emotion descriptions were updated from the client jewel outcomes.
  Saved sources and Cargo descriptions were checked, and sampled renders were
  reviewed. A direct rollback would have restored stale outcomes on some
  pages.
- `Module:Game/tags` gained the keys needed by the affected Aldur pages while
  retaining existing keys and labels. The saved source and sampled infobox
  previews were checked.

## Check the live pages first

Some script-error entries and Cargo lookups still reflected stale parses after
the edits. Full-page parses are needed before treating infobox previews as
proof of recovery.

1. Recheck the affected full pages, category membership and Cargo rows by page
   ID and metadata ID after jobs run. Distinguish stale parses from missing or
   duplicate rows. Get approval for a small targeted reparse if needed, verify
   it, and do not reapply the tag diff.
2. Run **Wiki → Compare pages → Missing item modifiers** against current
   revisions. Verify redirects and Cargo, review ranges, and obtain approval
   before creating pages. Check the cited items after indexing. Avoid a full
   sync for this repair.
3. Reclassify remaining script errors from current parser output. Separate
   unknown-tag and missing-modifier causes from articles needing individual
   investigation, and keep intentional tracking categories.
4. Finish the read-only modifier namespace capture and verify continuation,
   redirects, unique IDs and an independent index before comparing. Never use
   an interrupted snapshot to infer absence. Sandbox the Module:Mod reader
   change before a wider update. Review class mappings and held item drafts
   separately.
5. The release workflow checks dependencies before saving and stops subsequent
   batches on detected script errors. A guided repair action that groups
   causes, previews a fix, requests approval and rechecks affected articles
   remains unfinished. Delayed indexing can escape an immediate check.

Targeted suites and pinned export checks passed during development. A final
full-suite rerun and investigation of partial item translation warnings remain
open.
