# Agent instructions

Use conventional git commit messages.
Commit after every significant change.

## Goose migration

Read [the migration plan](docs/plans/goose.md) before porting. Use
[goose-port](.agents/skills/goose-port/SKILL.md) for implementation and
[goose-parity](.agents/skills/goose-parity/SKILL.md) for comparisons and review.
Keep installs, caches, temporary builds and generated binaries on the HDD.
Use `tools/goose`, not a global compiler. Keep Python runnable as the reference.
