"""Shared helpers for tests that read real game tables."""

from PyPoE.game.formats import dat
from PyPoE.game.formats.table_paths import find_table, table_candidates, table_is_64bit, table_key


def find_table_path(file_system, file_name, specification, x64):
    try:
        path, _ = find_table(
            file_name, file_system.get_file, sequel=specification.sequel, prefer_x64=x64 or None
        )
    except FileNotFoundError:
        return None
    return path


def missing_table_reason(file_name, specification, x64, data_root=None):
    candidates = table_candidates(file_name, sequel=specification.sequel, prefer_x64=x64 or None)
    reason = f"{file_name} is not in the cache (tried {', '.join(candidates)})"
    if data_root:
        reason += f" (data root: {data_root})"
    return reason


def read_dat_file(file_system, file_name, specification, x64):
    path, raw = find_table(
        file_name, file_system.get_file, sequel=specification.sequel, prefer_x64=x64 or None
    )
    data_file = dat.DatFile(table_key(file_name), specification=specification)
    data_file.read(file_path_or_raw=raw, use_dat_value=False, x64=table_is_64bit(path))
    return data_file, path
