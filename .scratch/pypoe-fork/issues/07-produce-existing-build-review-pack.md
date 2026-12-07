# 07: Produce a review pack for the existing PoE 2 build

**What to build:** Give wiki maintainers a local review pack for the base item, gems, and skill-granting unique covered by the existing-build export.

**Blocked by:** 03: Export active and support gems from the existing build; 04: Export a named unique with its granted skill; 05: Make local batch exports repeatable.

**Status:** ready-for-agent

- [ ] Produce wikitext, a manifest with the pinned inputs and coverage, and a clear list of records that failed or require manual review.
- [ ] Generate reviewable wikitext diffs when a prior wiki export or revision is supplied. Without a baseline, label the output as a new export rather than claiming changes.
- [ ] If two verified builds are available, report additions, changes, removals, and disabled records by stable ID. A failure or missing coverage is never a removal.
- [ ] The current-build review can be completed without 1.0 or a second build. The workflow makes no live wiki edits.
