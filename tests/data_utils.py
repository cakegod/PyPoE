"""Shared helpers for tests that read real game tables."""

from PyPoE.poe.file import dat


def table_candidates(file_name, specification, x64):
    stem = file_name
    for suffix in (".datc64", ".dat64", ".dat"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break

    if getattr(specification, "sequel", 1) == 2:
        prefixes = ("Data/Balance", "Data")
        suffix = ".datc64"
    else:
        prefixes = ("Data",)
        suffix = ".datc64" if x64 else ".dat"
    return tuple("%s/%s%s" % (prefix, stem, suffix) for prefix in prefixes)


def find_table_path(file_system, file_name, specification, x64):
    candidates = table_candidates(file_name, specification, x64)
    for path in candidates:
        try:
            file_system.get_file(path)
        except FileNotFoundError:
            continue
        return path
    return None


def missing_table_reason(file_name, specification, x64, data_root=None):
    candidates = table_candidates(file_name, specification, x64)
    reason = "%s is not in the cache (tried %s)" % (
        file_name,
        ", ".join(candidates),
    )
    if data_root:
        reason += " (data root: %s)" % data_root
    return reason


def read_dat_file(file_system, file_name, specification, x64):
    path = find_table_path(file_system, file_name, specification, x64)
    if path is None:
        raise FileNotFoundError(missing_table_reason(file_name, specification, x64))
    data_file = dat.DatFile(file_name, specification=specification)
    data_file.read(
        file_path_or_raw=file_system.get_file(path),
        use_dat_value=False,
        x64=x64,
    )
    return data_file, path
