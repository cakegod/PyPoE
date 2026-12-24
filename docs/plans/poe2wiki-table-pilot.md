# Can the wiki graph replace handwritten tables?

**Pilot: start with Witchhunter.** On the 2026-12-17 poe2wiki.net snapshot,
seven ascendancy tables had the same notable ID set as the saved passive
records, and both manually maintained labels matched on all 59 rows. This
supports deriving the roster and 118 labels, not publishing a replacement.
Order, link targets, styling and rendered output were not tested.

| Article revision | Rows | Matching prerequisite and preceding labels |
| --- | ---: | ---: |
| [Witchhunter](https://www.poe2wiki.net/index.php?oldid=137951) | 8 | 16 |
| [Lich](https://www.poe2wiki.net/index.php?oldid=137963) | 9 | 18 |
| [Tactician](https://www.poe2wiki.net/index.php?oldid=137950) | 10 | 20 |
| [Shaman](https://www.poe2wiki.net/index.php?oldid=137897) | 8 | 16 |
| [Oracle](https://www.poe2wiki.net/index.php?oldid=137948) | 8 | 16 |
| [Martial Artist](https://www.poe2wiki.net/index.php?oldid=137968) | 8 | 16 |
| [Warbringer](https://www.poe2wiki.net/index.php?oldid=137944) | 8 | 16 |

Warbringer also has an isolated non-notable `AscendancyWarrior2Small4`
(revision 123028) with no tree connections. It contributes no path. All
reachable in-class edges in the seven cases were reciprocal.

## What the graph added

The tables are only partly handwritten. Follow `Page:Witchhunter` →
`Template:Psl` → `Template:Passive skill link` → `Module:Passive skill link`.
The graph locates the renderer and candidate Cargo reads. The module at
revision 110344 lines 241–251 confirms `format=tablerow` already supplies
Skill and Modifiers. Each matching ID had a name and nonempty `stat_text`.
Do not rebuild these cells. The missing work is selecting rows and deriving
the last two columns. `Template:Query ascendancy passive skills` already
queries stats but does not establish those path relationships.

The native graph gives identities and parameter source lines, **not** a
ready-made table generator. This experiment used a separate offline join:

1. Verify the archive using `tools.wiki_archive` as in the
   [maintainer guide](../guides/maintainer-agent.md). Snapshot SHA-256:
   `b697f211f1696a68198db289cda00c8eed227b5ef01e6c97de7c3e75ed9e6fd9`.
   Among non-redirect main pages, `(?ms)^\{\|.*?^\|\}` found 390 blocks on
   250 pages. This includes layout and template rows, misses indented or
   generated tables and does not parse nesting. Not a count of manual tables.
2. Full `index-source` stopped at `Template:Slingshot609TreeTest/styles.css`
   (invalid or repeated page). Instead, repackage archived revisions as
   API-shaped JSON for `maintainer index`: 27 articles with `Preceding Passive`,
   `Passive Skill:` pages containing `ascendancy_class`, the three renderer
   pages above, Template and Module `Passive skill`, `Module:Passive skill table`,
   the query template, `Cultivated unique item` and `Atziri's Splendour` title
   prefix (620 pages). No live API or Cargo query.
3. Set aside nine `rowspan` tables. Run `table-review` on table 1 of each of
   the other 18 using the first `Template:Psl` rule from
   `tools/ci/goose-maintainer-task-eval.sh`, pinning the article and module
   snapshot. Compare explicit `Passive:` keys against **all** `is_notable=True`
   IDs in the matching `ascendancy_class`, not just IDs in the article.
4. Require direct `game identity` and `passes parameter` evidence; replay
   revision and line against the original `Passive skill` arguments. Traverse
   `tree1_connections` within class as undirected edges from the sole
   `is_ascendancy_starting_node=True`. On a unique shortest path back to the
   root, take the nearest other notable for Prerequisite and the immediate
   predecessor for Preceding Passive (root or missing prerequisite: `{{n/a}}`).
   Compare literal text or displayed wikilink label, not markup. Hold missing
   or ambiguous paths. This tests a hypothesis, not game allocation rules.

## Where a generic replacement fails

- **Amazon 137884:** `AscendancyHuntress1Notable6` and `…Notable5` say
  Evasion; the two paths give Elemental Damage. The latter prerequisite is
  Elemental Infusion versus Elemental Surge. Review rather than overwrite:
  the saved passive revisions (123380, 123379) may themselves be stale.
  Chronomancer, Stormweaver and Titan also disagree on labels.
- **Invoker** has tied paths. **Spirit Walker** has a multi-condition
  prerequisite. **Blood Mage** and **Ritualist** include custom rows.
  **Abyssal Lich** lacks a class-local root. **Disciple of Varashta** has
  incomplete direct evidence. **Smith of Kitava** has 12 additional notables
  in a separate table; class membership alone overselects.
- Grouped tables (Gemling Legionnaire, Infernalist, Acolyte of Chayula,
  Deadeye, Pathfinder, Knight, Master-at-Arms, Assassin, Infiltrator) need
  explicit grouping rules before comparison.

## Cheaper wins without a graph

- **Uncut gem, Uncut Skill Gem, Uncut Spirit Gem, Uncut Support Gem:** four
  byte-identical drop-level tables. Transclude one shared table. This
  eliminates copies but does not derive thresholds from game data.
- **Atziri's Splendour:** seven pages repeat the same eight modifier IDs in
  the order of the Vaal cultivation table on `Cultivated unique item` 138597.
  The Armour and Energy Shield variant (133760) lists only five, omitting the
  boots, gloves and helmet effects. Preserve that exception pending review.
  `UniqueOnlySocketSoulCores1` belongs to a separate unreplaceable list.

Next test: capture Witchhunter's actual Cargo rows, verify the root and
connections against the same-build tree, then compare a sandbox render with
all eight existing rows including links and order. The archived wiki alone
cannot establish current game truth or runtime equivalence.
