# 09: Make PoE 2 base-item lookup work through the CLI

**What to build:** Give an editor a scriptable way to search for and look up a supported PoE 2 base item, then copy or save its result.

**Blocked by:** 08: Make cached item lookup fast.

**Status:** ready-for-agent

- [ ] Verify representative English equipment, flasks, charms, and ordinary currency, including equipment with an implicit modifier and with an inherent skill. Named uniques and gems are outside this editor workflow.
- [ ] Lookup uses an explicit game or deliberately configured default. Ambiguous names list candidate IDs, and exact ID lookup selects the requested record. Search does not run the full exporter.
- [ ] Readable text is the default. Provide wikitext, versioned JSON, and direct file output without requiring an output directory or setup command.
- [ ] JSON preserves types, units, and stable game-scoped IDs, and distinguishes missing, zero, and unavailable values. Offline command checks cover exit status, clean stdout, known values, and wikitext accepted by the template contract.
