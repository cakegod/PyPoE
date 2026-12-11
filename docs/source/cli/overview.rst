Command-line overview
=====================

.. code-block:: sh

    pypoe update                           # Review an existing PoE 2 article
    pypoe export unique Widowhail           # Try a bundled snapshot offline
    pypoe data download BUILD               # Download and verify game data
    pypoe settings                          # See saved settings

``update`` checks the exact build and shows the proposed change before any
login or wiki write. See :doc:`wiki` for publishing and preview options.

``export`` never edits the wiki and never downloads game data. For an item or
gem infobox, use ``pypoe export item "Falling Thunder"``. Use ``-o FILE`` to
save the result, ``--patch BUILD`` for a specific local patch, or ``--data-dir
DIR`` for an installation or custom cache. Run ``pypoe export --help`` for
export kinds and ``pypoe export KIND --help`` for selectors and formats.

``pypoe export all --patch BUILD`` runs the PoE 2 release export suite offline
and prints a summary. Add ``--output-dir DIR`` to retain the rendered pages,
manifest and page stream. The release suite covers items (excluding skill
gems), snapshot uniques, modifiers, passives, areas, Lua data, and ascendancies.
Individual exports include other builders such as skills and monsters.

From a checkout, prefix examples with ``uv run --locked``. ``python -m PyPoE``
runs the same CLI. PyPoE 2.0 does not provide the old command spellings or
launchers.
