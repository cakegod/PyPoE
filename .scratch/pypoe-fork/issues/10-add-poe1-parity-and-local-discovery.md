# 10: Add PoE 1 parity and verified local discovery

**What to build:** Make the same base-item workflow work for PoE 1 and find matching local game installations for both games on Windows and Linux.

**Blocked by:** 09: Make PoE 2 base-item lookup work through the CLI.

**Status:** ready-for-agent

- [ ] Representative PoE 1 equipment, flasks, and ordinary currency pass the text, JSON, and wikitext checks used for the supported editor workflow.
- [ ] Both platforms have documented, tested discovery paths. An explicit game directory remains available, and a wrong-game directory cannot silently satisfy a lookup.
- [ ] Game-specific interpretation stays separate while source selection and CLI conventions are shared. If readers are reused in one process, cover two games and two builds without leaking translations or data between them.
- [ ] Real local-data checks identify the selected build and schema for both games.
