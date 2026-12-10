Config
==============================================================================

``pypoe config`` shows the config file, saved values, defaults, and invalid
settings. The default file is ``~/.PyPoE/exporter.conf`` on Linux and macOS,
and ``%APPDATA%\PyPoE\exporter.conf`` on Windows. Use ``pypoe --config PATH``
before the command to select another file. Help and read-only commands never
create or rewrite the config.

.. code-block:: sh

    pypoe config set poe2_data_dir /data/0.5.5.10
    pypoe config get poe2_data_dir --raw
    pypoe config unset poe2_data_dir

Use ``unset`` to restore a default instead of editing the file by hand.

.. list-table:: Settings
   :header-rows: 1

   * - Name
     - Purpose
   * - ``poe2_data_dir``
     - PoE 2 installation, extracted data, or patch directory.
   * - ``ggpk_path``
     - PoE 1 installation or data directory.
   * - ``version``
     - Default DAT schema and PoE 1 installation type. Accepts names such as
       ``STABLE``, ``GENERATED`` and ``POE2``.
   * - ``language``
     - Language for game data; defaults to English.
   * - ``distributor``
     - PoE 1 Windows installation lookup; defaults to ``ALL``.
   * - ``out_dir``
     - Destination directory for local wiki output.
   * - ``temp_dir``
     - Legacy PoE 1 wiki workspace. After setting it, run ``pypoe setup perform``.

For PoE 2, ``PYPOE2_DATA_DIR`` takes precedence over the saved directory. A
command-line ``--data-dir`` or ``--patch`` takes precedence over either.
