# Move PyPoE to Goose

Replace complete user workflows, not the Python architecture. Delete the old
implementation at each cutover, not at the end of the migration.
The [wiki graph](../guides/maintainer.md) is frozen.

## Current engine boundary

Use the [native build](../../README.md#build-the-experimental-native-cli-linux-x86-64)
for offline work and new PoE 2 builds. Keep using Python for cache repairs,
PoE 1 downloads, the terminal interface and live wiki updates.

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
