import os
import struct
import sys

from PyPoE.game import constants
from PyPoE.game import schemas as specification
from PyPoE.game.formats import dat
from PyPoE.game.installation import PoEPath
from PyPoE.game.storage.bundle import Index
from PyPoE.game.storage.ggpk import FileRecord, GGPKFile
from PyPoE.support.exit_codes import ExitCode

__all__ = []


def spec_unknown(size: int, i: int = 0) -> str:
    if size == 0:
        return ""
    spec = "Field("
    out: list[str] = []
    while size >= 4:
        out.append(spec)
        out.append("    name='Unknown%s'," % i)
        out.append("    type='int',")
        out.append("),")
        size -= 4
        i += 1

    mod = size % 4
    for _j in range(0, mod):
        out.append(spec)
        out.append("    name='Unknown%s'," % i)
        out.append("    type='byte',")
        out.append("),")
        i += 1

    return " " * 12 + ("\n" + " " * 12).join(out)


def _file_record(ggpk: GGPKFile, path: str) -> FileRecord:
    """Return the file record at ``path``, refusing directories."""
    record = ggpk[path].record
    if not isinstance(record, FileRecord):
        raise TypeError("%s is a directory in the ggpk, not a file" % path)
    return record


def run() -> ExitCode:
    out: list[str] = []

    installation_path = os.path.join(
        PoEPath(
            version=constants.VERSION.STABLE, distributor=constants.DISTRIBUTOR.GGG
        ).get_installation_paths()[0],
        "content.ggpk",
    )
    existing_set: set[str] = set(specification.load(version=constants.VERSION.STABLE).keys())

    ggpk = GGPKFile()
    ggpk.read(installation_path)
    ggpk.directory_build()

    index = Index()
    index.read(_file_record(ggpk, Index.PATH).extract())

    file_set: set[str] = set()

    for name in index.get_dir_record("Data").files:
        if not name.endswith(".dat"):
            continue

        # Not a regular dat file, ignore
        if name in ["Languages.dat"]:
            continue

        file_set.add(name)

    new = sorted(file_set.difference(existing_set))

    for fn in new:
        fr = index.get_file_record("Data/" + fn)
        fr.bundle.read(_file_record(ggpk, fr.bundle.ggpk_path).extract())
        binary = fr.get_file()
        data_offset = binary.find(dat.DAT_FILE_MAGIC_NUMBER)
        n_rows = struct.unpack("<I", binary[0:4])[0]
        if data_offset < 4:
            raise ValueError("%s: no DAT magic number, cannot infer the field layout" % fn)
        if n_rows == 0:
            raise ValueError("%s: table has no rows, cannot infer the field layout" % fn)
        record_length = (data_offset - 4) // n_rows

        out.append(
            """    '%s': TableSpec(
        fields=(
%s
        ),
    ),"""
            % (fn, spec_unknown(record_length))
        )

    print("\n".join(out))
    return ExitCode.SUCCESS


if __name__ == "__main__":
    sys.exit(run())
