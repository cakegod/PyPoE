# 08: Make cached item lookup fast

**What to build:** Let an editor get a quick item summary from previously prepared local data without starting the full wikitext export or rebuilding the game index.

**Blocked by:** 01: Export one verified local PoE 2 item.

**Status:** ready-for-agent

- [ ] A fresh process can resolve an item by name or ID using a small persisted lookup index without network access.
- [ ] A change in the game, build, schema, language, or index format cannot return a result from an incompatible index.
- [ ] Report first index creation, raw-bundle-cache lookup, derived-index lookup, and full wikitext separately. The initial target is under two seconds for a cached summary on a documented reference machine, including process startup.
- [ ] Verify the summary against the game data without generating every item's wikitext to populate the cache.
