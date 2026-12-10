Command-line overview
==============================================================================

Use ``pypoe --help`` to list the commands and ``pypoe COMMAND --help`` to see
options. For a first run with no setup, print a page from the bundled PoE 2
unique-item snapshot:

.. code-block:: sh

    pypoe --quiet poe2wiki uniques --name Widowhail --print

``pypoe fetch`` downloads or verifies local patch data, ``pypoe dat`` lists and
exports tables, and ``pypoe wiki`` / ``pypoe poe2wiki`` build pages. Maintainers
can generate a schema module with ``pypoe schema --output FILE``.

``python -m PyPoE`` runs the same CLI. The older ``pypoe_exporter``,
``pypoe_fetch`` and ``pypoe_schema_import`` launchers remain available.

No setup is needed for fetching, table exports, or PoE 2 wiki builds.
See :doc:`config` for optional saved settings and :doc:`setup` for the legacy
PoE 1 wiki workspace.
