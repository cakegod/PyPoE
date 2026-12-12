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


def spec_unknown(size: int) -> str:
    ints, remainder = divmod(size, 4)
    return "\n".join(
        f'            Field(name="Unknown{i}", type="{kind}"),'
        for i, kind in enumerate(["int"] * ints + ["byte"] * remainder)
    )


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
    existing = specification.load(version=constants.VERSION.STABLE)

    ggpk = GGPKFile()
    ggpk.read(installation_path)
    ggpk.directory_build()

    index = Index()
    index.read(_file_record(ggpk, Index.PATH).extract())

    tables = {name for name in index.get_dir_record("Data").files if name.endswith(".dat")}
    for fn in sorted(tables - existing.keys() - {"Languages.dat"}):
        fr = index.get_file_record("Data/" + fn)
        fr.bundle.read(_file_record(ggpk, fr.bundle.ggpk_path).extract())
        binary = fr.get_file()
        data_offset = binary.find(dat.DAT_FILE_MAGIC_NUMBER)
        if data_offset < 4:
            raise ValueError("%s: no DAT magic number, cannot infer the field layout" % fn)
        n_rows = struct.unpack_from("<I", binary)[0]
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
