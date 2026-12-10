DAT table export
==============================================================================

From the same directory, fetch and export one PoE 2 table:

.. code-block:: sh

    pypoe dat list --poe2 ItemClass
    pypoe fetch --poe2 --patch 0.5.5.10 --tables ItemClasses
    pypoe dat json out/items.json --poe2 --patch 0.5.5.10 --files ItemClasses

``dat list`` searches names in the schema; it doesn't inspect the cache.
``--files`` accepts bare names such as ``ItemClasses``, names such as
``ItemClasses.dat``, or exact client paths such as
``Data/Balance/ItemClasses.datc64``. Specify ``--files`` if you fetched only
a subset of tables. If you omit ``--files``, the exporter
tries all tables in the selected schema; tables not in the index or on disk
are skipped. To point at a game or custom patch directory, substitute
``--data-dir PATH`` for ``--patch``.

JSON
------------------------------------------------------------------------------

JSON exports are arrays of tables. Each table contains ``filename``, ``header``
and ``data``. With ``--use-object-format``, headers and records are keyed by
column name instead of stored as arrays. The directory is created if needed.

Parquet
------------------------------------------------------------------------------

Install PyPoE with the ``parquet`` extra, then use:

.. code-block:: sh

    pypoe dat parquet out --poe2 --patch 0.5.5.10 --files ItemClasses

This writes ``out/ItemClasses.parquet`` with the physical DAT columns and a
zero-based ``_rowid``. References are numeric. Join only between tables from
the same game and patch.
