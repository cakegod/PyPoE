# Start here: evidence-first wiki maintenance

The native maintainer is an offline evidence workbench for an agent, not a
writer or a gameplay simulator. Build `tools/goose build goose/bench/maintainer.goose
--offline -o .cache/goose/maintainer` (commands below use that executable as
`maintainer`). The [command reference](maintainer.md) specifies input formats,
limits and output contracts.

| Task | Start with | Verify before concluding |
| --- | --- | --- |
| Find a skill, item, wiki template, CSS class or dependency | `query` or `query-batch`, exact typed IDs and `\| intent` | `context` or `investigate` with saved revisions |
| Compare game builds and prioritize wiki review | `patch-triage`, then `project-drafts`/`patch-triage-bound` for missing gem variants | `investigate`, exact-source `field-edits`; `field-lineage` where supported |
| Investigate template/Lua/Cargo or layout changes | `wiki-impact`, `query` with `code`, `cargo` or `style` | `coverage-verified`, captured `observe`/`cargo-observed`; static source is not executed |
| Refresh saved sources | `generation-base`, `recent-changes`, `recent-changes-generation`, `tools.wiki_refresh`, `generation-apply` | `index-generation`; inspect held changes, use active generation only |
| Replace a handwritten table with reusable row rendering | [maintenance-task](maintainer-task.md) with declared keys, columns and pinned source adapters | `table-review` and actual render comparison; preserve authored values unless reviewed |
| Check precise client/official artifact fields | `official-tree`, `passive-topology`, `world-lineage`, `quest-lineage`, `crafting-lineage` | Exact sidecar columns and pinned raw artifact/locator replay |

## 1. Answer a question from source

1. Keep the game facts, wiki facts and seven-column evidence separate. Pin
   each supplied artifact. For saved Python audit archives, use
   `python -m tools.wiki_archive AUDIT_DIR FRESH_DIR` for verified compressed
   SHA/count and byte-preserving JSONL shards; then
   `maintainer index-source wiki FRESH_DIR/source-spec.json`. For large
   JSONL collections build `maintainer source-locator local FRESH_DIR/source-spec.json`
   once. API snapshots use `index`; the locator is JSONL-only.
2. Ask several narrow questions in one bundle, e.g. `requests.json`:

   ```json
   [
     {"query":"Skill:FireballPlayer | game","limit":20},
     {"query":"Page:Fireball | code","limit":20},
     {"query":"CargoTable:skill | cargo","limit":20}
   ]
   ```

   Run `maintainer investigate game.tsv wiki.facts.tsv wiki.evidence.tsv
   requests.json 60 65536 snapshot.json`. For JSONL use `investigate-located`
   with the same first six arguments, followed by `local.source-locator.bin`
   and its source spec. For an active generation use `investigate` with
   `--generation MANIFEST SOURCE_SPEC` instead of snapshots. Do not mix modes.
   The sum of requested limits must fit the row allowance. A small byte
   budget can omit rows even if every query ran; inspect per-query omissions.
3. Follow returned route IDs to evidence and passages. Cite typed entity,
   exact predicate/value, source revision/line/qualifier or raw artifact and
   locator. `matched_source` means the lexical observation was reproduced;
   `matched_metadata` is not a content excerpt. `direct` is a validated
   source observation, not confirmed gameplay. Game facts are supplied data.
   Requery a narrower typed entity, or obtain the exact missing source,
   when ambiguity, stale/conflicting revisions or truncation matter.
   Never turn `no_hits`, omitted detail, or an unsupported modality into
   an absence/deletion claim. Optional prose is lexical, untrusted, and
   available only with ordinary saved API snapshots.

## 2. Review a patch without inventing edits

1. Create old/new game fact files from distinct declared pinned builds.
   Use `project-drafts` with exact draft capture metadata to include supported
   exported fields. Keep `triage-capture.json` bound to old/new build labels
   and the four SHA-256 pins (`old_sha256`, `new_sha256`, `wiki_sha256`,
   `evidence_sha256`); an optional generation pin further identifies scope.

   ```sh
   maintainer patch-triage triage-capture.json old-game.tsv new-game.tsv \
     wiki.facts.tsv wiki.evidence.tsv 100 65536 > queue.json
   ```

   Review the shared delta groups and separate old/new witness paths. A
   summary with null target arrays deliberately omits target detail; obtain
   the exact target/count from its retained trigger or the full patch report.
   Candidate or held reviews never authorize an edit. For a missing explicit
   gem variant, `patch-triage-bound` adds the old capture/drafts, new
   capture/drafts and source spec after the ordinary arguments. It checks
   the exact identity tuple and supplied source; it does not add direct
   identity edges or establish uniqueness across uncaptured wiki pages.
2. Select `investigation_request` objects from relevant reviews, at most
   32 per `investigate` call and within the sum-of-limits allowance. Read
   exact source and current field. `field-edits TOPIC OLD_DRAFTS NEW_DRAFTS
   LIMIT BYTE_LIMIT API_JSON...` (or `--generation MANIFEST SOURCE_SPEC`)
   produces bounded numeric review proposals only. Require exact identity,
   current revision, source digest/span, prior value and supported transform;
   no name-only matching or user-visible publication by this tool.
3. Keep refresh evidence immutable. The detailed guide shows the initial
   `generation-base`/`recent-changes`/`generation-apply` sequence. Between
   discovery and apply use `python -m tools.wiki_refresh PLAN FRESH_DIR
   --replay CAPTURE_MANIFEST` to replay exact response bytes (or explicitly
   authorized anonymous `--live` read). A stale/ahead/held/moved revision
   fails the refresh; replan, don't remap or suppress. Index current active
   rows with `index-generation`, never the union of historical raw shards.
   For subsequent changes use `recent-changes-generation RC_SPEC MANIFEST
   SOURCE_SPEC LIMIT BYTE_LIMIT`; it reopens the sealed active selection
   and verifies the exact ordered, absolute pinned artifacts, never the
   union of historical rows. Neither completion markers nor pins
   authenticate source authorship or establish full namespace coverage.

## Raw source review: exact columns, not a graph join

Raw review sidecars share the seven-column header below. Entity namespaces
and relation names are exact; a source number or row locator is local to its
own manifest/build. Official-tree `TreeNode` and `TreeSkillOverride` IDs are
not interchangeable. `in`/`out` adjacency does not establish preceding passive
progression. `unlockConstraint.nodes` preserves explicit references, not
inferred AND/OR rules. Stats, variant effects, granted-skill text, nested gem
tabs/pages and properties are raw recorded fields, not guaranteed game grants.

For exact bounded lookup against an immutable, independently pinned `.tree.tsv`
(or other raw review sidecar), preserve source order and duplicate occurrences:

```sh
(
set -eu
SIDE=out/tree.tree.tsv; SOURCES=out/tree.sources.tsv
test "$(sha256sum -- "$SIDE" | cut -d ' ' -f1)" = "$SIDE_SHA256"
test "$(sha256sum -- "$SOURCES" | cut -d ' ' -f1)" = "$SOURCES_SHA256"
export ENTITY='TreeNode:28254' RELATION='unlockConstraint.nodes' VALUE=''
export LC_ALL=C
stage=$(mktemp); trap 'rm -f -- "$stage"' EXIT
awk -F '\t' '
BEGIN { e=ENVIRON["ENTITY"]; r=ENVIRON["RELATION"]; v=ENVIRON["VALUE"]
        if(e=="" && (r=="" || v=="")) { bad=1; exit 1 } }
FILENAME==ARGV[1] {
  if(FNR==1) { if($1!="source") {bad=1; exit 1}; next }
  if($1 !~ /^(0|[1-9][0-9]*)$/ || $1 in ids) {bad=1; exit 1}
  ids[$1]=1; sources++; next
}
FNR==1 {
  if($0!="source\tlocator\tentity\trelation\tvalue\tdetail\tcertainty") {bad=1; exit 1}
  header=1; print; next
}
NF!=7 || !($1 in ids) {bad=1; exit 1}
(e=="" || $3==e) && (r=="" || $4==r) && (v=="" || $5==v) {
 matched++
 if (!full && kept<64 && bytes+length($0)+1<=16384) { print; kept++; bytes+=length($0)+1 }
 else full=1
}
END { if(bad || !header || !sources) exit 1
 printf "matched=%d returned=%d omitted=%d data_bytes=%d\n", matched,kept,matched-kept,bytes > "/dev/stderr"
}' "$SOURCES" "$SIDE" > "$stage"
cat -- "$stage"
)
```

A literal keeps its leading `=` and escaping. For many selectors, make one
scan using anchored, regex-escaped complete columns with `rg` or an exact
field dispatcher, enforcing both per-selector and global output bounds. Do
not `sort -u` away duplicate evidence. Replay the selected source through its
native producer when actual raw provenance is required. Source indices and
pins qualify only local captured data; they never confer edit authorization.
