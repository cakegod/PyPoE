Wiki exporters
==============

Use ``pypoe_exporter wiki --help`` for Path of Exile and
``pypoe_exporter poe2wiki --help`` for Path of Exile 2. Each command selects
its own schema and wiki. The configured game directory must contain the
corresponding game data.

Preview a local export
----------------------

.. code-block:: console

   $ pypoe_exporter wiki items item name Fireball --print
   $ pypoe_exporter poe2wiki skill by_id Fireball --write

Local output requires no wiki account. With ``--wiki``, use
``--wiki-dry-run --wiki-diff`` to preview edits against existing pages.
Adding ``--write`` saves patches under ``diff/``. The explicit
``--wiki-purge-cache all`` option still touches and purges pages during a
dry run. Omit it for a read-only preview.

Where changes belong
--------------------

* ``GameData`` binds one filesystem, schema and language. Raw DAT exports
  and relational reads use the same path rules. Translation lookups belong
  to the reader that supplied the data.
* ``PyPoE.poe.sim.skills`` derives the constant and changing parts of a skill.
  Its output contains game values and translated text, independent of wiki markup.
* ``wiki/parsers`` and ``poe2wiki/parsers`` own game-specific field names and rules.
  Shared selectors, columns and rendering live in ``wiki_common``.
* A parser returns a list of ``Export`` objects. Local output calls
  ``export.render()``. Publishing calls ``export.render(source)`` for each
  candidate title. A result of ``None`` asks the publisher to try the next
  title. Only ``WikiPublisher`` applies the decision made by ``PublishPolicy``.

Adding a field
--------------

Use a ``Column`` to describe a projection. The predicate sees the raw value
before the formatter runs. A template declares which manually edited fields
to retain.

.. code-block:: python

   from PyPoE.cli.exporter.wiki_common.columns import Column, positive, project
   from PyPoE.cli.exporter.wiki_common.model import Export
   from PyPoE.cli.exporter.wiki_common.templates import WikiTemplate

   class AreaTemplate(WikiTemplate):
       NAME = "Area"
       COPY_KEYS = ("release_version",)

   columns = (Column("Name", "name"), Column("Level", "level", when=positive))
   fields = project({"Name": "Example", "Level": 4}, columns)
   export = Export("Area:Example", "area.txt", AreaTemplate(fields))
   text = export.render("{{Area|release_version=1.0}}")

For direct Python callers, the former result keys ``wiki_page``, ``out_file``,
``text`` and ``wiki_message`` correspond to ``export.titles``, ``export.filename``,
``export.content`` and ``export.summary``. Use ``export.render()`` to get text.
