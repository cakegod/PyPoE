Wiki builders
==============================================================================

For a single PoE 2 export, start with ``pypoe gem NAME``, ``pypoe item NAME``,
or ``pypoe unique NAME``. The output is local wikitext, printed by default.
``gem`` prints a ``Skill`` template; use ``item`` for the full ``Item``
template with the same skill text. Both keep labeled sections such as Melee
and Projectile in ``stat_text`` and quality lines in ``quality_type1_stat_text``.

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

For PoE 2 single-builder commands, ``--wiki --wiki-dry-run`` previews without
publishing. Adding ``--wiki-diff`` reads the live wiki to compare pages. Plain
``--wiki`` is a live publish action, not a local preview.
