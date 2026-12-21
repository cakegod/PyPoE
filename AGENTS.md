# Agent instructions

Use conventional git commit messages.
Commit after every significant change.

## Goose

For aardappel Goose, use the [Goose language skill](.agents/skills/goose/SKILL.md).
Its references and examples are from [immutex/goose-language](https://github.com/immutex/goose-language/tree/063e5ce97ccc785588a6f71f18fa69eaa6ff409d) (MIT).
Use `tools/goose` in place of `goose` in all examples. Keep installs, caches
and build outputs on the HDD under `.cache/goose/`. The pinned v2026.6
compiler and its bundled documentation take precedence over the skill.

For migration tasks, follow [the project plan](docs/plans/goose.md) and keep Python runnable.

Follow [Phase 3.5](docs/plans/goose.md#phase-35-test-migration) for each port:
start with failing shared pytest contracts or equivalent native tests, reuse
fixtures, then run both backends and update the migration inventory. Never
count Python-only tests or differential comparisons as native coverage.
