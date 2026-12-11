Settings
========

``pypoe settings`` shows your configuration file, defaults and saved values.
The file is not created until you change a setting. For example:

.. code-block:: sh

    pypoe settings set poe2_data_dir /data/0.5.5.10
    pypoe settings get poe2_data_dir --raw
    pypoe settings unset poe2_data_dir

Use ``--config FILE`` to work with a separate settings file. For a one-off
export use ``--data-dir`` or ``--patch`` instead of changing settings. PoE 1
uses ``ggpk_path`` for the local data root. No workspace setup is required.
