# 05: Make local batch exports repeatable

**What to build:** Give a maintainer a scoped batch they can rerun against the same local build and trust to produce the same results.

**Blocked by:** 01: Export one verified local PoE 2 item.

**Status:** ready-for-agent

- [ ] A batch produces wikitext and an export manifest with pinned inputs, covered records, stable IDs, target page titles, and individual failures.
- [ ] Exporting the same belt twice does not add a duplicate charm-slot implicit. Exporting another item in between does not change the belt's result.
- [ ] A record's output agrees between individual and batch export, and a failed record remains visible in the manifest instead of silently disappearing.
