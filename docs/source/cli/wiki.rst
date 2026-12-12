Wiki and data commands
======================

Use ``pypoe update preview "Short Bow" -o edits.json`` to review an existing
PoE 2 item article against build ``1.0.0.1``. Override with ``--patch BUILD``.
Preview never logs in or publishes. After review, only ``pypoe update publish edits.json``
can write the planned changes. For patch-day steps and bot authentication, see the
`release-day runbook <https://github.com/Project-Path-of-Exile-Wiki/PyPoE/blob/master/docs/guides/release.md>`_.

Use ``pypoe export item NAME`` to generate wikitext without editing the wiki.
For PoE 2 gems use ``pypoe gem export NAME`` to print compact ``Item``
wikitext offline. All gem commands use build ``1.0.0.1`` unless overridden.
The local cache stores game files, not
rendered pages. An export still
reads the data it needs and renders the page. Add ``--debug`` to see routine
translation diagnostics, or ``--quiet`` to hide progress messages. Use
``pypoe data download BUILD`` if you need to fetch data for offline work. For
specialized builders, including PoE 1 and full offline batch checks, use
``pypoe export --help``.

For non-gem items, ``pypoe export item NAME --format lua -o item.lua`` writes a loadable Lua
module containing the projected template argument strings, not raw game data.
For multiple records, use ``--split -o DIR`` to write one module per file. The
live ``Template:Item`` does not load these files. For richer source rows rather
than an alternative spelling of the template arguments, use ``gem inspect``.

Export a compact gem package
----------------------------

``pypoe gem export "Falling Thunder" --patch BUILD -o DIR`` writes the compact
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

``pypoe gem check`` checks every eligible base gem in a complete client.
Add ``-o REPORT.json`` for details or ``--data-dir CLIENT_DIR`` for a local client. The report lists each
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

Use an exact name or the ``metadata_id`` (``base_item_id`` for a named variant)
from the article. ``gem inspect`` is offline and cannot publish.

.. code-block:: sh

    pypoe data download 1.0.0.1 --check
    pypoe gem inspect "Ice Nova" -o source.json
    pypoe gem inspect "Ice Nova" --article original.wiki --base-revision 127224 -o review.json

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
