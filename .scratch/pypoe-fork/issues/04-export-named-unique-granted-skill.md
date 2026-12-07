# 04: Export a named unique with its granted skill

**What to build:** Let a maintainer export a named unique's own wikitext with its modifiers and granted skill from the existing PoE 2 build.

**Blocked by:** 01: Export one verified local PoE 2 item; 02: Prove local named-unique data is available.

**Status:** ready-for-agent

- [ ] When the local evidence supports it, resolve the unique by its own name or ID and verify its name, base item, modifiers, granted skill ID, and level in the target wiki template.
- [ ] If required local data is unavailable, report the exact gap for manual review and leave the record unverified. Do not emit base-item data or wiki-sourced values as a verified unique export.
- [ ] Repeating the export from the same pinned inputs gives equivalent wikitext without mutating game data or contacting the wiki.
