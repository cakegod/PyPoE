# Minimal data fixture

This directory holds one real table from Path of Exile 3.30.0.6. It lets a
fresh clone test the reader, the generated specification and the JSON export
without a game install or a network download.

- `Data/ItemClasses.datc64` is 22,081 bytes and has 105 rows.
- Source: the 3.30.0.6 cache, bundle
  `Bundles2/Folders/6/data.datc64.bundle.bin`.
- Extracted with `FileSystem.get_file("Data/ItemClasses.datc64")`.
- There is no `Bundles2/_.index.bin` and no `Content.ggpk`. `FileSystem` falls
  back to the file on disk.
- `tests/integration/test_dat_export.py` reads the table and runs the real JSON export
  handler against this directory.

The data is a small sample for tests. It is not a full game data set.
