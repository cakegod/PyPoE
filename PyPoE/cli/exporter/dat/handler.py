"""
.dat export base handler

Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/cli/exporter/dat/handler.py                                |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id: f7dc59e72259727d51283bdccba740d9046a1380 $                  |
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

# Python
import struct

# 3rd-party
from tqdm import tqdm

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter import config
from PyPoE.cli.exporter.util import get_content_path

# self
from PyPoE.poe.file import dat, specification
from PyPoE.poe.file.file_system import FileSystem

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
            files = set()
            unknown = []

            for requested in args.files:
                file_name = requested
                for suffix in (".datc64", ".dat64"):
                    if file_name.endswith(suffix):
                        file_name = file_name[: -len(suffix)] + ".dat"
                        break
                else:
                    if not file_name.endswith(".dat"):
                        file_name += ".dat"

                if file_name in spec:
                    files.add(file_name)
                else:
                    unknown.append(requested)

            if unknown:
                raise DatExportError(
                    "Table(s) not in the specification: %s" % ", ".join(sorted(unknown))
                )

            files = list(files)
            files.sort()
            args.files = files

        if not args.files:
            raise DatExportError("No tables selected.")

        args.spec = spec

    def _find_dat_file(self, file_system, dir_path, name):
        """Find the bundle file for a table and return its path and bytes."""
        stem = name[:-4] if name.endswith(".dat") else name
        candidates = [
            dir_path + stem + ".datc64",
            dir_path + stem + ".dat64",
            dir_path + stem + ".dat",
        ]

        for file_path in candidates:
            try:
                return file_path, file_system.get_file(file_path)
            except FileNotFoundError:
                continue

        raise DatExportError(
            'Table "%s" not found. Looked for: %s (root: %s).'
            % (name, ", ".join(candidates), file_system.root_path)
        )

    def _read_dat_files(self, args, prefix=""):
        path = get_content_path()

        console(prefix + "Loading file system...")

        file_system = FileSystem(root_path=path)

        console(prefix + "Reading .dat files")

        dat_files = {}
        lang = args.language or config.get_option("language")
        dir_path = "Data/"
        if lang != "English":
            # ggpk_data = index.get_dir_record("Data/%s" % lang)
            dir_path = "Data/%s/" % lang
        for name in tqdm(args.files):
            try:
                file_path, data = self._find_dat_file(file_system, dir_path, name)
            except DatExportError:
                if getattr(args, "fail_on_missing", False):
                    raise
                console(
                    'Skipping table "%s": not in %s' % (name, file_system.root_path),
                    msg=Msg.warning,
                )
                continue

            df = dat.DatFile(name, args.spec)

            if len(data) >= 4 and struct.unpack("<I", data[:4])[0] == 0:
                # A zero-row table has no record to validate the row size against.
                # Keep it as a present, empty table instead of failing the read.
                df.reader = dat.DatReader(
                    name, specification=args.spec, use_dat_value=False, x64=True
                )
            else:
                df.read(file_path_or_raw=data, use_dat_value=False, x64=True)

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
