Game data and tables
====================

Use the exact build number your data should represent:

.. code-block:: sh

    pypoe data tables ItemClass
    pypoe data download 1.0.0.1 --table ItemClasses
    pypoe data download 1.0.0.1 --table ItemClasses --check
    pypoe export table ItemClasses --patch 1.0.0.1 -o items.json

``data tables`` lists schema names and does not need game files. ``data
download`` downloads the build into the local cache; use ``--check`` to verify
without downloading. Repeat ``--table`` for multiple tables, or omit it to
fetch the standard set (the PoE 2 catalogue or the PoE 1 core tables).

Table export accepts multiple names or exact game paths. Use ``--all`` instead
of names to export tables present locally. Explicitly named tables must all be
present. The default game is PoE 2; use ``--game 1`` for PoE 1 data. Pin a
cached build with ``--patch`` or use ``--data-dir`` for a specific local root.

Use ``--objects`` for named columns, ``--virtual-fields`` for virtual headers,
``--record-length`` for row lengths and ``--ascii`` for escaped output.
JSON is the default and prints to stdout if no file is specified. Install the
``parquet`` extra to write one typed file per table:

.. code-block:: sh

    pypoe export table ItemClasses --patch 1.0.0.1 --format parquet -o out

To generate a schema module for development, supply an output file. Without
a source file or HTTP(S) URL, this downloads the upstream JSON schema:

.. code-block:: sh

    pypoe data schema schema.json --game 1 --adapt-version stable -o generated.py
