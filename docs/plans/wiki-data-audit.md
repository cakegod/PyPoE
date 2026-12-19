# PoE2Wiki data audit — 2026-12-15

**Historical audit record.** The English `1.0.0.4.3` client cache and the
`.cache/verify-live/` artifacts for this run are not present in this checkout.
The quantitative snapshot and catalog counts from that run cannot be verified
from the bundled data, so they were removed from this document. Current
bundled snapshot counts that can be checked in this checkout are listed in
[the PoE 2 unique item guide](../guides/poe2-uniques-1.0.md).

## Scope of the historical check

The run compared article drafts for gems, base items, modifiers, passive
skills, areas and ascendancies with the exported client rows. It checked field
values, identifiers, links and selection rules. Unheld drafts were not
approved for publication, and skips were kept separate from holds.

Holds covered missing or private translations, missing source inputs,
conflicting ranges, incomplete links, and records that could not be tied to
an available client row. Missing passive graph membership was treated as a
reason to review, not proof that a record was obsolete. Unavailable,
historical and unreleased records were kept separate from broken pages.

The Lua module and table catalog checks compared module references, weights,
counts, tags and keywords with the local catalog. Unknown field labels and
missing lookup keys were reported for explicit row access instead of choosing
an arbitrary match. The checks established consistency with the decoder; they
did not independently prove the schema interpretation.

## Local artifacts

The version-specific files were retained only in `.cache/verify-live/`, which
is ignored by Git. That directory and the `1.0.0.4.3` cache are absent here.
The historical run was not reproducible from this checkout.

The release integration commands remain available for machines with a
matching English cache; see [export](../guides/export.md) and
[release](../guides/release.md). Keep specific release holds until missing
inputs, associations and rendered behavior can be established independently.
