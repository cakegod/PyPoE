Wiki and data commands
======================

Use ``pypoe update`` to update an existing PoE 2 item or gem article. It asks
for the exact game build and wiki title, verifies or downloads the data,
and shows a diff before any login or write. Use ``--preview`` to stop after
showing the diff. For patch-day steps and bot authentication, see the
`release-day runbook <https://github.com/Project-Path-of-Exile-Wiki/PyPoE/blob/master/docs/guides/release.md>`_.

Use ``pypoe export item NAME`` for a local item or gem template; it never edits
the wiki. The local cache stores game files, not rendered pages. An export still
reads the data it needs and renders the page. Add ``--debug`` to see routine
translation diagnostics, or ``--quiet`` to hide progress messages. Use
``pypoe data download BUILD`` if you need to fetch data for offline work. For specialized builders, including PoE 1 and full offline batch
checks, use ``pypoe export --help``.

Review changes to one existing gem article
------------------------------------------

Use the gem's exact ``metadata_id`` (or ``base_item_id`` for a named variant)
from its article source. Fetch and verify the build the wiki intends to use;
``0.5.5.10`` below is a reproducible example, not a recommendation to publish
an old patch. ``export source`` is offline and does not have a publish option.

.. code-block:: sh

    pypoe data download 0.5.5.10 --check
    pypoe export source --patch 0.5.5.10 \
        Metadata/Items/Gems/SupportGemPerpetualCharge > perpetual-source.json
    pypoe export source --patch 0.5.5.10 \
        Metadata/Items/Gems/SupportGemPerpetualCharge \
        --article perpetual-original.wiki --base-revision 127224 > perpetual-review.json

Save the actual article source (not its rendered HTML) to the input file.
The report records the local source build, source rows and diagnostic findings,
a field-by-field comparison with the current exporter, and hashes for the
inputs and candidate. Source snapshots retain separate gem XP, effect timing,
stat-set scaling, and quality rows, even when the existing ``Item`` format
cannot display them. Row locators are valid only for the specified build.
Neither every source row nor every proposed difference is a publishable
mechanical fact. Keep the report and authorized input files with the reviewed
run; record the exporter commit and old/new wiki revision IDs separately if
using a checkout or after applying a manual change.

To write a proposal, explicitly select only the mechanics you verified. For
example, add ``--field stat_text --proposed perpetual-proposed.wiki`` to the
article command. Repeat ``--field`` for more than one field. With no fields
selected only a report is generated. The input file is never edited. The
proposal must be a new path and is not created for a no-op. Unselected fields,
other templates and article prose stay intact. The command refuses ambiguous
or mismatched records and does not remove existing fields; review deletions
and manually corrected values separately. If the current layout cannot
represent the gem, its source-only report still works.

For a manual pilot, use normal wiki editing on one existing article. For
a guided bot update, use ``pypoe update``. Recheck that the article is still at the
reviewed revision, preview the selected change and review the wiki's actual
diff before saving. Afterwards check the card, progression and relevant Cargo
rows and list output. If they differ unexpectedly, stop and revert only the
reviewed changes (merge with any intervening human changes). No data-page
creation, table rebuild or purge is part of this workflow.
