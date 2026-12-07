# 11: Download pinned game data and reuse it offline

**What to build:** Let a PoE 2 editor with no game installed approve a bounded first download, then repeat the same lookup offline.

**Blocked by:** 09: Make PoE 2 base-item lookup work through the CLI.

**Status:** ready-for-agent

- [ ] Interactive use explains the selected game and download before asking for approval. Automation can opt in explicitly without prompts.
- [ ] Resolve a single build per operation, show progress, and enforce a byte budget. Fetching uses timeouts and bounded retries for transient errors; a decode failure does not retry the download.
- [ ] The cache accepts only complete, verified files associated with the selected source and build. Concurrent or interrupted writes cannot expose a partial file as usable.
- [ ] Demonstrate a clean-machine download, budget exhaustion, interruption and recovery, and a repeat lookup with networking disabled. Distinguish missing cached data from incompatible schema and never silently switch builds.
