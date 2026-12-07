# 06: Speed up the verified local export workload

**What to build:** Reduce the largest avoidable cost in a verified single-record export and the scoped local batch, with evidence that the output did not change.

**Blocked by:** 05: Make local batch exports repeatable.

**Status:** ready-for-agent

- [ ] Record a repeatable baseline on pinned local data, including the host, wall time, CPU time, peak memory, and tables and rows parsed.
- [ ] Separate initialization, table and relation reading, translation work, and rendering sufficiently to identify the largest avoidable cost.
- [ ] Improve the measured limiting path and report before-and-after results on the same input. Representative field values and wikitext still agree.
