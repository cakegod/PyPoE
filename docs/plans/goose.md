# Move PyPoE to Goose

Replace complete user workflows, not the Python architecture. Delete the old
implementation at each cutover, not at the end of the migration.
The [wiki graph](../guides/maintainer.md) is frozen.

## Current engine boundary

Use the [native build](../../README.md#build-the-experimental-native-cli-linux-x86-64)
for both games’ downloads, repairs and offline verification. PoE 2
`batch export` runs all 14 configured jobs in Goose. The legacy console
entry point launches that same binary; it does not construct Python records.
On English 1.0.1.2.2, all 31,187 ordered pages and their review manifest match
the preceding exporter byte for byte. `execution_complete` does not mean
every record is publishable: held, skipped and local-only drafts remain,
and PoE 2 gem articles use the separate gem exporter.

The installed PoE 1 batch still uses Python until all of its jobs are native.
The experimental native PoE 1 batch reports unported jobs as failures and
never falls back. Native family isolation and cancellation have been tested
on Linux, not on macOS or Windows. Python still runs the terminal interface
and live wiki updates.

## Direction

- Keep the CLI for scripts. Replace the terminal UI with a local browser
  interface using the same Goose exporters. No hosted service or frontend
  build system. Let editors share reports without installing PyPoE.
- Preserve user outcomes, not terminal-specific interactions. Test each
  replacement natively before retiring the corresponding Python behavior.
- Keep local drafts separate from publication. Require explicit review and
  confirmation for changes to the wiki.

## Cutover

Compare output, time and peak memory on the same inputs. Test fresh installs,
upgrades, offline use, settings, credentials and existing drafts on Linux,
macOS and Windows. Switch launchers with the workflows they start.

The [test inventory](goose-tests.md) tracks collected cases, not passes or
feature completion. Run `bash tools/ci/goose-inventory.sh` after `make reference`.
Shared cases still need a native replacement. Review differences before copying
`.cache/goose/inventory.md` into the repository.

### Feature ownership during the cutover

Keep the executable and its composition at the root. Place the implementation, tests, fixtures and any necessary native adapter for a workflow together: `batch/`, `items/`, `skills/`, `gems/`, `passives/`, `modifiers/`, `areas/`, `monsters/`, `modules/` and `artwork/`. Introduce a directory when it collects real files; a single small feature need not start a package. `game/`, `formats/`, `storage/`, `source/` and `release/` contain behavior used by multiple features. The root integration tests should cover only behavior crossing those boundaries. Discover tests recursively; do not keep a second hand-maintained feature inventory. Move each group once its ongoing edits are committed, preserving all entry points, fixture provenance and pinned release hashes.
