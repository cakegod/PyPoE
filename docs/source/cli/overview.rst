Command-line overview
==============================================================================

Use ``pypoe --help`` to list the commands and ``pypoe COMMAND --help`` to see
options. For a first run with no setup, print a page from the bundled PoE 2
unique-item snapshot:

.. code-block:: sh

    pypoe unique Widowhail

To export local game data:

.. code-block:: sh

    pypoe fetch --poe2
    pypoe gem "Falling Thunder"
    pypoe item "Blacksmith's Whetstone" -o whetstone.wiki
    pypoe table ItemClasses -o item-classes.json

The short commands print output by default, accept ``-o FILE`` to save it,
and never edit the wiki. Any progress and warnings are sent to stderr. Use
``--data-dir DIR`` for a game directory or custom cache, or ``--patch VERSION``
for a local patch in the default cache. Neither export option downloads data.

Use ``pypoe dat`` for batch table exports and Parquet or ``pypoe poe2wiki`` /
``pypoe wiki`` for advanced wiki workflows. Maintainers can generate a schema
module with ``pypoe schema --output FILE``.

From a checkout, prefix the examples with ``uv run``. ``python -m PyPoE`` runs
the same CLI; the older ``pypoe_exporter``, ``pypoe_fetch``, and
``pypoe_schema_import`` launchers remain available.

See :doc:`config` for optional saved settings and :doc:`setup` for the legacy
PoE 1 wiki workspace.
