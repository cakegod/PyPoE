# Goose test matrix

Run on 2026-12-31 from the shared VM against the real Goose compiler (`v2026.6`, runtime `7dae532b125a`) and the `goose-test` framework pinned by `tools/goose-test` (`ce937f2280b75d0c1defb0279417a4e362d6bb34`).

## Setup

```sh
ln -sfn "$PWD/.cache/goose-toolchain/goose-v2026.6-linux-x64" .cache/goose/goose-v2026.6-linux-x64
cache="$PWD/.cache/goose-toolchain"
export GOOSE_CC="$PWD/tools/goose-toolchain/cc" CC="$PWD/tools/goose-toolchain/cc" CXX="$PWD/tools/goose-toolchain/cc"
export CPATH="$cache/sysroot/usr/include:$cache/sysroot/usr/include/x86_64-linux-gnu"
export LIBRARY_PATH="$cache/sysroot/usr/lib/x86_64-linux-gnu" LD_LIBRARY_PATH="$cache/sysroot/usr/lib/x86_64-linux-gnu"
tools/goose build goose/tests/support/arguments_cli.goose --offline -o .cache/goose/arguments
tools/goose build goose/main.goose --offline -o .cache/goose/pypoe
for f in $(find goose -name "*.test.goose" | sort); do bash tools/goose-test run "$f" --native --permissive --allow-skipped; done
```

`--permissive --allow-skipped` lets optional pinned-data rows and framework per-row no-assertion rows pass as skips; the matrix therefore measures Goose runtime behavior, not missing optional caches. Without those flags, 35 suites fail only on optional skips or `no assertions` rows.

## Summary

| Result | Suites |
|---|---:|
| Passed | 133 |
| Failed (runtime/assertion/environment) | 7 |
| Compile/link failed in Goose test harness | 8 |
| **Total** | **148** |

## Failed suites

| Suite | Seconds | Output summary | First failure |
|---|---:|---|---|
| `goose/release/tests/catalog.test.goose` | 45 | 22 passed, 1 failed, 0 skipped | FAIL goose/release/tests/catalog > lua query uses real shards and preserves null zero and false: goose/release/tests/catalog.test.goose:48: failure: cannot start or capture lua5.1: No such file or directory |
| `goose/release/tests/special_binary.test.goose` | 26 | 0 passed, 1 failed, 0 skipped | FAIL goose/release/tests/special binary > special binary roundtrip: goose/release/tests/special_binary.test.goose:14: failure: cannot start or capture lua5.1: No such file or directory |
| `goose/tests/articles.test.goose` | 29 | 9 passed, 1 failed, 0 skipped | FAIL goose/tests/articles > item articles: goose/tests/articles.test.goose:22: failure: invalid it name: numeric names are reserved for t.each: 0 |
| `goose/tests/gem_format.test.goose` | 21 | 57 passed, 1 failed, 1 skipped | FAIL goose/tests/gem format > fixed levels: goose/tests/gem_format.test.goose:207: failure: invalid it name: numeric names are reserved for t.each: 0 |
| `goose/tests/local_client.test.goose` | 21 | 8 passed, 1 failed, 0 skipped | FAIL goose/tests/local client > lookup: expected \|name = Uncut Skill Gem |
| `goose/tests/replay.test.goose` | 14 | 282 passed, 28 failed, 0 skipped | FAIL goose/tests/replay > replay > row104-missing map is reported before any images or split files: replay_helpers.goose:127: --seed 1 --case 104: row 'row104-missing map is reported before any images or split files': expected exit 1, got 2 |
| `goose/tests/validation.test.goose` | 20 | 9 passed, 1 failed, 0 skipped | FAIL goose/tests/validation > passive selection: validation_helpers.goose:144: failure: passive\|export\|--id\|x\|--game\|1: expected PoE 2, got Error: Provide --data-dir DIR to read local game files.\n |

## Compile/link failed suites

| Suite | Seconds | Reason |
|---|---:|---|
| `goose/profiling/tests/semantic.test.goose` | 0 | goose-test wrapper compile error: `no matching overload for call to check` / `return from execute` |
| `goose/storage/tests/storage.test.goose` | 0 | goose-test wrapper compile error: recursive call cycle through `directory_paths` / `cached_slices`, `return from execute` |
| `goose/tests/arguments.test.goose` | 90 | link error: undefined `content_sha256`, `file_sha256`, `dat_close` (Goose test-generated C does not link source objects) |
| `goose/tests/packed.test.goose` | 0 | goose-test wrapper compile error: recursive call cycle through `mixed_numbers` / `alignment`, `return from execute` |
| `goose/tests/removals.test.goose` | 9 | goose-test wrapper compile error: recursive call cycle through `retired_pages`, `return from execute` |
| `goose/tests/textures.test.goose` | 26 | link error: undefined `content_md5` (Goose test-generated C does not link source objects) |
| `goose/tests/translations.test.goose` | 1 | goose-test wrapper compile error: `no matching overload for call to check`, `return from execute` |
| `goose/tests/workflows.test.goose` | 0 | goose-test wrapper compile error: unknown `exists`, `return from execute` |

## Failure classification

- **Missing optional fixture data** (pinned PoE 1/PoE 2 caches): item_outcomes, item_components, poe1_batch, poe1_item_currency, module_legacy, etc. These pass with `--allow-skipped`.
- **Missing external tools**: `lua5.1`/`luajit` for `goose/release/tests/catalog.test.goose` and `special_binary.test.goose`; ImageMagick 7 for artwork rows (those rows skip); `.cache/pypoe/3.30.0.6` PoE 1 cache for replay rows 134-149/158.
- **Goose runtime/test mismatch or environment**: `goose/tests/local_client.test.goose` lookup formatting; `goose/tests/validation.test.goose` passive-selection guidance; `goose/tests/replay.test.goose` 28/310 rows on missing caches/artwork and three output differences.
- **Goose test framework incompatibility**: `invalid it name: numeric names are reserved for t.each: 0` in articles/gem_format; compile/link failures above. The Blood port does not patch Goose tests or Goose source.

## Full matrix

| Suite | Result | Seconds | Output |
|---|---|---:|---|
| `goose/areas/tests/area_export.test.goose` | pass | 18 | 2 passed, 0 failed, 0 skipped |
| `goose/browser/tests/renderer.test.goose` | pass | 38 | 2 passed, 0 failed, 0 skipped |
| `goose/formats/tests/idl.test.goose` | pass | 7 | 3 passed, 0 failed, 0 skipped |
| `goose/formats/tests/keyvalues.test.goose` | pass | 12 | 8 passed, 0 failed, 0 skipped |
| `goose/formats/tests/mat_table.test.goose` | pass | 7 | 3 passed, 0 failed, 0 skipped |
| `goose/formats/tests/table_paths.test.goose` | pass | 10 | 504 passed, 0 failed, 0 skipped |
| `goose/game/tests/readers.test.goose` | pass | 15 | 13 passed, 0 failed, 0 skipped |
| `goose/incursion/tests/atlas.test.goose` | pass | 6 | 3 passed, 0 failed, 0 skipped |
| `goose/incursion/tests/rooms.test.goose` | pass | 14 | 1 passed, 0 failed, 0 skipped |
| `goose/knowledge/tests/derive.test.goose` | pass | 9 | 1 passed, 0 failed, 0 skipped |
| `goose/knowledge/tests/generation.test.goose` | pass | 9 | 3 passed, 0 failed, 0 skipped |
| `goose/knowledge/tests/inspector.test.goose` | pass | 10 | 3 passed, 0 failed, 0 skipped |
| `goose/knowledge/tests/knowledge_history.test.goose` | pass | 8 | 3 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_cargo_observed.test.goose` | pass | 25 | 3 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_cargo_query_plan.test.goose` | pass | 46 | 5 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_corpus.test.goose` | pass | 24 | 9 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_coverage.test.goose` | pass | 57 | 3 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_dependencies.test.goose` | pass | 53 | 5 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_derive_graph.test.goose` | pass | 27 | 5 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_draft_projection.test.goose` | pass | 30 | 2 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_field_edits.test.goose` | pass | 32 | 4 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_field_lineage.test.goose` | pass | 18 | 2 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_game_page.test.goose` | pass | 14 | 6 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_generation.test.goose` | pass | 16 | 5 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_identity_join.test.goose` | pass | 16 | 6 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_index_cache.test.goose` | pass | 17 | 1 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_invalidation.test.goose` | pass | 13 | 1 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_investigate.test.goose` | pass | 38 | 3 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_lua_cargo.test.goose` | pass | 16 | 15 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_observed.test.goose` | pass | 6 | 7 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_official_tree.test.goose` | pass | 24 | 4 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_passages.test.goose` | pass | 21 | 7 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_patch_plan.test.goose` | pass | 17 | 18 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_prose.test.goose` | pass | 15 | 6 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_quest_authored.test.goose` | pass | 11 | 1 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_raw_lineage.test.goose` | pass | 14 | 4 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_recent_changes.test.goose` | pass | 13 | 3 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_retrieval.test.goose` | pass | 12 | 14 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_table_review.test.goose` | pass | 16 | 5 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_task_retrieval.test.goose` | pass | 22 | 2 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_triage.test.goose` | pass | 19 | 4 passed, 0 failed, 0 skipped |
| `goose/maintainer/tests/maintainer_wikitext.test.goose` | pass | 8 | 13 passed, 0 failed, 0 skipped |
| `goose/maps/tests/map_batch.test.goose` | pass | 88 | 0 passed, 0 failed, 1 skipped |
| `goose/maps/tests/map_labels.test.goose` | pass | 2 | 1 passed, 0 failed, 0 skipped |
| `goose/maps/tests/map_tiers.test.goose` | pass | 3 | 1 passed, 0 failed, 0 skipped |
| `goose/modifiers/tests/mod_prices.test.goose` | pass | 4 | 1 passed, 0 failed, 0 skipped |
| `goose/modifiers/tests/mod_rows_worker.test.goose` | pass | 14 | 1 passed, 0 failed, 1 skipped |
| `goose/modifiers/tests/poe1_mod_parity.test.goose` | pass | 16 | 0 passed, 0 failed, 5 skipped |
| `goose/monsters/tests/filter_cli.test.goose` | pass | 14 | 0 passed, 0 failed, 1 skipped |
| `goose/monsters/tests/monster_export.test.goose` | pass | 14 | 3 passed, 0 failed, 0 skipped |
| `goose/monsters/tests/monster_rows_worker.test.goose` | pass | 7 | 1 passed, 0 failed, 1 skipped |
| `goose/passives/tests/image_destinations.test.goose` | pass | 8 | 0 passed, 0 failed, 1 skipped |
| `goose/passives/tests/passive_links.test.goose` | pass | 22 | 2 passed, 0 failed, 0 skipped |
| `goose/passives/tests/passive_nodes.test.goose` | pass | 3 | 1 passed, 0 failed, 0 skipped |
| `goose/passives/tests/poe1_passives.test.goose` | pass | 49 | 1 passed, 0 failed, 2 skipped |
| `goose/passives/tests/poe2_passive_projection.test.goose` | pass | 50 | 0 passed, 0 failed, 1 skipped |
| `goose/patch_report/tests/patch_report.test.goose` | pass | 5 | 5 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/constraints.test.goose` | pass | 3 | 2 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/discovery.test.goose` | pass | 4 | 3 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/editor_index.test.goose` | pass | 3 | 1 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/equality.test.goose` | pass | 2 | 1 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/evidence.test.goose` | pass | 7 | 12 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/export_audit.test.goose` | pass | 5 | 15 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/graph.test.goose` | pass | 6 | 21 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/history.test.goose` | pass | 4 | 11 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/identity.test.goose` | pass | 5 | 7 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/item_diff.test.goose` | pass | 4 | 7 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/learning.test.goose` | pass | 4 | 2 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/logic.test.goose` | pass | 4 | 5 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/patterns.test.goose` | pass | 7 | 9 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/profiling.test.goose` | pass | 5 | 10 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/recovery.test.goose` | pass | 4 | 4 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/render_inputs.test.goose` | pass | 5 | 8 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/routes.test.goose` | pass | 3 | 3 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/semantic.test.goose` | compile/link fail | 0 | Native compile/link failed: goose/profiling/tests/semantic.test.goose (native) |
| `goose/profiling/tests/source_stream.test.goose` | pass | 4 | 2 passed, 0 failed, 0 skipped |
| `goose/profiling/tests/support_gates.test.goose` | pass | 5 | 5 passed, 0 failed, 0 skipped |
| `goose/release/tests/catalog.test.goose` | fail | 45 | 22 passed, 1 failed, 0 skipped |
| `goose/release/tests/catalog_client.test.goose` | pass | 4 | 2 passed, 0 failed, 0 skipped |
| `goose/release/tests/special_binary.test.goose` | fail | 26 | 0 passed, 1 failed, 0 skipped |
| `goose/selection/tests/regex_filters.test.goose` | pass | 3 | 4 passed, 0 failed, 0 skipped |
| `goose/storage/tests/storage.test.goose` | compile/link fail | 0 | Native compile/link failed: goose/storage/tests/storage.test.goose (native) |
| `goose/tables/tests/tables.test.goose` | pass | 1 | 4 passed, 0 failed, 0 skipped |
| `goose/tests/area_monster_export.test.goose` | pass | 33 | 0 passed, 0 failed, 1 skipped |
| `goose/tests/arguments.test.goose` | compile/link fail | 90 | Native compile/link failed: goose/tests/arguments.test.goose (native) |
| `goose/tests/articles.test.goose` | fail | 29 | 9 passed, 1 failed, 0 skipped |
| `goose/tests/artwork.test.goose` | pass | 7 | 1 passed, 0 failed, 2 skipped |
| `goose/tests/batch_acceptance.test.goose` | pass | 5 | 2 passed, 0 failed, 0 skipped |
| `goose/tests/batch_pinned.test.goose` | pass | 11 | 0 passed, 0 failed, 1 skipped |
| `goose/tests/batch_release.test.goose` | pass | 8 | 6 passed, 0 failed, 0 skipped |
| `goose/tests/catalogue_index.test.goose` | pass | 22 | 1 passed, 0 failed, 0 skipped |
| `goose/tests/cli.test.goose` | pass | 13 | 3 passed, 0 failed, 0 skipped |
| `goose/tests/client.test.goose` | pass | 19 | 2 passed, 0 failed, 1 skipped |
| `goose/tests/common.test.goose` | pass | 3 | 8 passed, 0 failed, 0 skipped |
| `goose/tests/dat.test.goose` | pass | 6 | 6 passed, 0 failed, 0 skipped |
| `goose/tests/dat_order.test.goose` | pass | 3 | 1 passed, 0 failed, 0 skipped |
| `goose/tests/dat_pointers.test.goose` | pass | 4 | 4 passed, 0 failed, 0 skipped |
| `goose/tests/description.test.goose` | pass | 4 | 22 passed, 0 failed, 0 skipped |
| `goose/tests/entity_labels.test.goose` | pass | 11 | 1 passed, 0 failed, 0 skipped |
| `goose/tests/gem_audit.test.goose` | pass | 15 | 27 passed, 0 failed, 0 skipped |
| `goose/tests/gem_format.test.goose` | fail | 21 | 57 passed, 1 failed, 1 skipped |
| `goose/tests/gem_roundtrip_keys.test.goose` | pass | 4 | 1 passed, 0 failed, 0 skipped |
| `goose/tests/gems.test.goose` | pass | 15 | 5 passed, 0 failed, 0 skipped |
| `goose/tests/installation.test.goose` | pass | 3 | 4 passed, 0 failed, 0 skipped |
| `goose/tests/item_components.test.goose` | pass | 56 | 2 passed, 0 failed, 2 skipped |
| `goose/tests/item_outcomes.test.goose` | pass | 62 | 2 passed, 0 failed, 1 skipped |
| `goose/tests/item_rules.test.goose` | pass | 13 | 54 passed, 0 failed, 0 skipped |
| `goose/tests/item_soulcores.test.goose` | pass | 29 | 1 passed, 0 failed, 1 skipped |
| `goose/tests/language.test.goose` | pass | 4 | 125 passed, 0 failed, 0 skipped |
| `goose/tests/layouts.test.goose` | pass | 4 | 6 passed, 0 failed, 0 skipped |
| `goose/tests/links.test.goose` | pass | 3 | 2 passed, 0 failed, 0 skipped |
| `goose/tests/local_client.test.goose` | fail | 21 | 8 passed, 1 failed, 0 skipped |
| `goose/tests/module_export.test.goose` | pass | 15 | 2 passed, 0 failed, 0 skipped |
| `goose/tests/module_legacy.test.goose` | pass | 44 | 3 passed, 0 failed, 1 skipped |
| `goose/tests/murmur2.test.goose` | pass | 4 | 9 passed, 0 failed, 0 skipped |
| `goose/tests/packaged_gem.test.goose` | pass | 9 | 1 passed, 0 failed, 0 skipped |
| `goose/tests/packed.test.goose` | compile/link fail | 0 | Native compile/link failed: goose/tests/packed.test.goose (native) |
| `goose/tests/passive_graph.test.goose` | pass | 6 | 7 passed, 0 failed, 0 skipped |
| `goose/tests/passive_rows.test.goose` | pass | 5 | 2 passed, 0 failed, 0 skipped |
| `goose/tests/poe1_batch.test.goose` | pass | 65 | 0 passed, 0 failed, 1 skipped |
| `goose/tests/poe1_item_currency.test.goose` | pass | 62 | 0 passed, 0 failed, 1 skipped |
| `goose/tests/poe1_item_titles.test.goose` | pass | 16 | 1 passed, 0 failed, 0 skipped |
| `goose/tests/quality.test.goose` | pass | 6 | 3 passed, 0 failed, 0 skipped |
| `goose/tests/reader_properties.test.goose` | pass | 14 | 2 passed, 0 failed, 0 skipped |
| `goose/tests/removals.test.goose` | compile/link fail | 9 | Native compile/link failed: goose/tests/removals.test.goose (native) |
| `goose/tests/replay.test.goose` | fail | 14 | 282 passed, 28 failed, 0 skipped |
| `goose/tests/reports.test.goose` | pass | 6 | 40 passed, 0 failed, 0 skipped |
| `goose/tests/review.test.goose` | pass | 25 | 45 passed, 0 failed, 0 skipped |
| `goose/tests/schemas.test.goose` | pass | 19 | 2409 passed, 0 failed, 0 skipped |
| `goose/tests/sections.test.goose` | pass | 3 | 3 passed, 0 failed, 0 skipped |
| `goose/tests/sha256_stream.test.goose` | pass | 4 | 1 passed, 0 failed, 0 skipped |
| `goose/tests/skill1_axes.test.goose` | pass | 26 | 1 passed, 0 failed, 1 skipped |
| `goose/tests/skill1_mechanics.test.goose` | pass | 27 | 1 passed, 0 failed, 1 skipped |
| `goose/tests/skill1_projection.test.goose` | pass | 33 | 0 passed, 0 failed, 1 skipped |
| `goose/tests/skill1_quality.test.goose` | pass | 33 | 2 passed, 0 failed, 1 skipped |
| `goose/tests/skill_stats.test.goose` | pass | 5 | 2 passed, 0 failed, 0 skipped |
| `goose/tests/skills.test.goose` | pass | 40 | 1 passed, 0 failed, 1 skipped |
| `goose/tests/snapshot.test.goose` | pass | 3 | 1 passed, 0 failed, 0 skipped |
| `goose/tests/source.test.goose` | pass | 7 | 5 passed, 0 failed, 0 skipped |
| `goose/tests/stat_filters.test.goose` | pass | 3 | 2 passed, 0 failed, 0 skipped |
| `goose/tests/stat_render.test.goose` | pass | 36 | 13 passed, 0 failed, 0 skipped |
| `goose/tests/textures.test.goose` | compile/link fail | 26 | Native compile/link failed: goose/tests/textures.test.goose (native) |
| `goose/tests/translation_cases.test.goose` | pass | 14 | 36 passed, 0 failed, 1 skipped |
| `goose/tests/translations.test.goose` | compile/link fail | 1 | Native compile/link failed: goose/tests/translations.test.goose (native) |
| `goose/tests/uncut_source.test.goose` | pass | 19 | 1 passed, 0 failed, 1 skipped |
| `goose/tests/unique.test.goose` | pass | 14 | 2 passed, 0 failed, 0 skipped |
| `goose/tests/validation.test.goose` | fail | 20 | 9 passed, 1 failed, 0 skipped |
| `goose/tests/workflows.test.goose` | compile/link fail | 0 | Native compile/link failed: goose/tests/workflows.test.goose (native) |
