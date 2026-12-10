Project Structure
=================

The installed package is ``PyPoE``; its source is in ``PyPoE/`` at the repository root.

* ``cli`` contains command entry points and configuration.
* ``table_export`` exports DAT tables. Wiki builders and publishers live under
  ``wiki.poe1`` and ``wiki.poe2``; shared wiki operations live in ``wiki``.
* ``game`` holds storage, formats, schemas, constants, and simulation code.
* ``resources`` holds data shipped with the package.
* ``support`` provides general utilities; ``legacy_ui`` is the optional desktop UI.

Outside the package, tests are split into ``tests/unit``, ``tests/integration``,
and opt-in ``tests/live``. Maintenance and release scripts are in ``tools``;
active guides and historical reports are in ``docs/guides`` and ``docs/history``.

Use the feature-based import paths for new code. Legacy import names are
preserved for existing clients.
