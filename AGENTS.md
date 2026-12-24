# Agent instructions

- Keep documentation minimal and direct. Explain decisions and user tasks, not what the code already says. Avoid details that need manual updates whenever the code changes.
- Commit each significant change with a conventional commit message.
- Keep installs, caches and builds on the HDD under `.cache/goose/`.
- Use the [Goose skill](.agents/skills/goose/SKILL.md) and `tools/goose`. Bundled v2026.6 docs override skill examples.
- Follow the [migration plan](docs/plans/goose.md). Start with native tests. As each workflow moves to Goose, migrate its callers and delete its Python code, replaced tests and unused dependencies in the same change. No archives, parallel implementations or Python fallbacks. Update the inventory.
- Match Python behavior, not its architecture. Maximize Goose performance: design compact typed layouts, use stable references and in-place construction, hoist repeated work, and minimize copies and FFI calls.
- Profile real workloads. Benchmark native time and peak RSS before and after; verify identical output. Keep measured wins without weakening safety.

- Keep development tools usable from a plain clone. Treat `tools/vendor/` as Git subtrees; keep project-wide formatting outside them. See README for updates.
