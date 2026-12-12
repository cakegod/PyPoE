Wiki and data commands
======================

Use ``pypoe update`` to update an existing PoE 2 base-item article. It asks
for the exact game build and wiki title, verifies or downloads the data,
and shows a diff before any login or write. Use ``--preview`` to stop after
showing the diff. For patch-day steps and bot authentication, see the
`release-day runbook <https://github.com/Project-Path-of-Exile-Wiki/PyPoE/blob/master/docs/guides/release.md>`_.

Use ``pypoe export item NAME`` to generate wikitext without editing the wiki.
For PoE 2 gems this always means compact ``Item`` wikitext, just like
``export gem``. Ordinary items and standalone skills use their existing format.
The local cache stores game files, not
rendered pages. An export still
reads the data it needs and renders the page. Add ``--debug`` to see routine
translation diagnostics, or ``--quiet`` to hide progress messages. Use
``pypoe data download BUILD`` if you need to fetch data for offline work. For
specialized builders, including PoE 1 and full offline batch checks, use
``pypoe export --help``.

For non-gem items, ``pypoe export item NAME --format lua -o item.lua`` writes a loadable Lua
module containing the projected template argument strings, not raw game data.
For multiple records, use ``--output-dir`` to write one module per file. The
live ``Template:Item`` does not load these files. For richer source rows rather
than an alternative spelling of the template arguments, use ``export source``.

Export a compact gem package
----------------------------

``pypoe export gem "Falling Thunder" --patch BUILD -o DIR`` writes the compact
``Item`` wikitext, PNG artwork, and an asset manifest to a new directory. Use
an exact metadata ID if a name is ambiguous and ``--effect ID`` to select a
variant. With ``--data-dir DIR``, use a local client of the specified build.
Otherwise missing bundles are fetched from GGG's official CDN using the
build's cached index. No files are uploaded. The compact infobox requires the
candidate ``Item`` and ``Skill`` modules; old infobox syntax is supported only when reading existing articles. See the
`gem-rendering guide <https://github.com/Project-Path-of-Exile-Wiki/PyPoE/blob/master/docs/guides/poe2-skill-rendering.md>`_
for sandbox setup and rollback.

Audit gem exports before publication
------------------------------------

``pypoe export gem-audit --patch BUILD --data-dir CLIENT_DIR -o REPORT.json``
checks every eligible base gem in a complete client. The report lists each
metadata/effect identity, deterministic value mismatches, and cases needing
review. It exits nonzero on errors, writes no wiki pages, and does not compare
the articles currently on the wiki or certify gameplay behavior.

For a downloaded build, omit ``--data-dir``. Use a full ``pypoe data download BUILD``
to include skill-specific translations. Add ``--baseline PREVIOUS.json`` to
compare against a reviewed version 2 report in the same language. Changes are
keyed by metadata and gem variant IDs and include individual level and stat
values. ``--fail-on-change`` makes differences return a nonzero exit status
even if there are no audit errors. Write the new report to a different file.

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

This is a read-only comparison. For a gem update, generate the compact
infobox and review the changes in the normal wiki editor. Recheck that the article is still at the
reviewed revision, preview the selected change and review the wiki's actual
diff before saving. Afterwards check the card, progression and relevant Cargo
rows and list output. If they differ unexpectedly, stop and revert only the
reviewed changes (merge with any intervening human changes). No data-page
creation, table rebuild or purge is part of this workflow.
