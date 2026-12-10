"""
.dat export base handler

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/dat/handler.py                                |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

Description
===============================================================================

.dat export base handler

Agreement
===============================================================================

See PyPoE/LICENSE
"""

# =============================================================================
# Imports
# =============================================================================

# 3rd-party
from tqdm import tqdm

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter import config
from PyPoE.cli.exporter.util import get_content_path

# self
from PyPoE.poe.file import dat, specification
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.table_paths import find_table, table_is_64bit, table_key

# =============================================================================
# Globals
# =============================================================================

__all__ = ["DatExportError"]

# =============================================================================
# Classes
# =============================================================================


class DatExportError(Exception):
    """A requested .dat table cannot be exported."""


class DatExportHandler:
    def add_default_arguments(self, parser):
        """

        :param parser:
        :type parser: argparse.ArgumentParser

        :return:
        """
        parser.set_defaults(func=self.handle)
        parser.add_argument(
            "--files",
            "--file",
            help=".dat files to export",
            nargs="*",
        )

        parser.add_argument(
            "-lang",
            "--language",
            help="Language subdirectory to use",
            dest="language",
            default=None,
        )

    def handle(self, args):
        ver = config.get_option("version")

        console("Loading specification for %s" % ver)

        spec = specification.load(version=ver)
        args.fail_on_missing = args.files is not None
        if args.files is None:
            args.files = list(spec)
        else:
            files = {}
            unknown = []

            for requested in args.files:
                file_name = table_key(requested)
                if file_name not in spec:
                    unknown.append(requested)
                elif file_name not in files or "/" in requested:
                    files[file_name] = requested

            if unknown:
                raise DatExportError(
                    "Table(s) not in the specification: %s" % ", ".join(sorted(unknown))
                )

            args.file_requests = files
            args.files = sorted(files)

        if not args.files:
            raise DatExportError("No tables selected.")

        args.spec = spec

    def _read_dat_files(self, args, prefix=""):
        path = get_content_path(args.spec.sequel)

        console(prefix + "Loading file system...")

        file_system = FileSystem(root_path=path)

        console(prefix + "Reading .dat files")

        dat_files = {}
        lang = args.language or config.get_option("language")
        for name in tqdm(args.files):
            requested = getattr(args, "file_requests", {}).get(name, name)
            try:
                file_path, data = find_table(
                    requested,
                    file_system.get_file,
                    sequel=args.spec.sequel,
                    language=lang,
                    prefer_x64=True,
                )
            except FileNotFoundError as exc:
                if getattr(args, "fail_on_missing", False):
                    raise DatExportError(f"{exc} (root: {file_system.root_path})") from exc
                console(
                    'Skipping table "%s": not in %s' % (name, file_system.root_path),
                    msg=Msg.warning,
                )
                continue

            df = dat.DatFile(name, args.spec)
            df.read(file_path_or_raw=data, use_dat_value=False, x64=table_is_64bit(file_path))

            dat_files[name] = df

        if not dat_files:
            raise DatExportError(
                "No tables found under %s for: %s" % (file_system.root_path, ", ".join(args.files))
            )

        args.files = list(dat_files)

        return dat_files


# =============================================================================
# Functions
# =============================================================================
