Wiki builders
==============================================================================

Use ``pypoe wiki --help`` for Path of Exile 1 or ``pypoe poe2wiki --help`` for
Path of Exile 2. To run a full local PoE 2 preview, fetch a complete patch first:

.. code-block:: sh

    pypoe fetch --poe2 --patch 0.5.5.10
    pypoe fetch --poe2 --patch 0.5.5.10 --check
    pypoe poe2wiki --patch 0.5.5.10 all

Stop if verification fails. ``all`` renders pages without saving them or
connecting to the wiki. With ``--wiki-titles FILE``, the report counts which
candidate titles already exist in that snapshot. Pass ``--patch`` or
``--data-dir`` before the builder name to select local input for that command.

To print a page, use a single builder with ``--print``. For example, this
one does not need game data:

.. code-block:: sh

    pypoe --quiet poe2wiki uniques --name Widowhail --print

For PoE 2 single-builder commands, ``--wiki --wiki-dry-run`` previews without
publishing. Adding ``--wiki-diff`` reads the live wiki to compare pages. Plain
``--wiki`` is a live publish action, not a local preview.
