# Agent instructions

- Keep documentation minimal and direct. Explain decisions and user tasks, not what the code already says. Avoid details that need manual updates whenever the code changes.
- Commit each significant change with a conventional commit message.
- Keep installs, caches and builds under `.cache/`.
- The repository is a native Blood implementation. Keep it free of interpreted-language tools, tests and fallbacks.
- Maximize Blood performance: design compact typed layouts, use stable references and in-place construction, hoist repeated work, and minimize copies and FFI calls.
- Profile real workloads. Benchmark native time and peak RSS before and after; verify identical output. Keep measured wins without weakening safety.
- Keep development tools usable from a plain clone. See README for updates.
