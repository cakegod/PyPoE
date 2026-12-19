# PoE2Wiki recovery, 16 December 2026 UTC

**Historical live-wiki note.** The `1.0.0.4.3` client cache, wiki revisions and
snapshots referenced below are not retained in this checkout. Counts from this
live pass are historical observations and cannot be reproduced here.

The English client build was 1.0.0.4.3. Recheck the build and current wiki revisions before using these observations. The only approved live changes in this pass were the 26 Liquid Emotion descriptions and the tag additions. No rune article, modifier, other module or asset was changed. No purge was requested from MediaWiki.

## Saved and verified

- Revisions [140951](https://www.poe2wiki.net/wiki/Special:Diff/140951) through [140976](https://www.poe2wiki.net/wiki/Special:Diff/140976) changed only the Item description on 26 Liquid Emotion pages. The exporter used the client jewel outcomes. A direct rollback would have restored stale outcomes on 11 of those pages. All 26 saved sources and Cargo descriptions matched. Six sampled renders passed.
- [Module:Game/tags revision 140977](https://www.poe2wiki.net/wiki/Special:Diff/140977) added 51 keys to 133212, retaining 1,326 existing keys and 24 labels. The saved source was verified. All 70 affected Aldur pages reference recognized tags. Three fresh infobox previews passed.

## Check the live pages first

At 05:12 UTC the script error category still contained 234 entries including all 70 Aldur articles. The 05:13 Cargo lookup returned no item rows for those 70. At 05:14 full-page parses still reported invalid tags on Legacy of Ashrend and Legacy of Bramblejack. Legacy of The Unleashed and Ashen Staff reported a missing name in Module:Item acquisition at line 401. Infobox previews alone do not establish recovery.

1. Recheck those four full pages, category membership and Cargo by page ID and metadata ID after jobs have run. Distinguish stale parses from missing or duplicate rows. If still needed, get approval for a small targeted reparse and verify it before any larger action. Do not reapply the tag diff.
2. Run **Wiki → Compare pages → Missing item modifiers** against current revisions. The focused scan found 171 existing and 46 absent pages among 217 implicit IDs. Verify redirects and Cargo, review the ranges and obtain approval before creating any. Check Adorned Coat and Aeonic Quarterstaff after indexing. Avoid a full sync for this repair.
3. Reclassify remaining script errors from current parser output. Before changes, 116 articles had unknown tags and 70 referenced 42 missing modifiers, with 15 in both groups. That explained 171 distinct articles and left 63 for separate investigation. Keep intentional tracking categories.
4. Finish the read-only modifier namespace capture and verify continuation, redirects, unique IDs and an independent index before comparing. Never use an interrupted snapshot to infer absence. Sandbox the Module:Mod reader change before a wider update. Review class mappings and held item drafts separately.
5. The release workflow checks dependencies before saving and stops subsequent batches on detected script errors. A guided repair action that groups causes, previews a fix, requests approval and rechecks the affected articles remains unfinished. Delayed indexing can escape an immediate check.

The full suite initially had one comparison menu badge failure. Its test was corrected and rerun. Targeted suites and three pinned export checks passed during development. A final full-suite rerun and investigation of two partial item translation warnings remain open.
