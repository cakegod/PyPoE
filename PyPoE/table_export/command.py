""".dat export base handler

.dat export base handler
"""

from tqdm import tqdm

from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_config import config
from PyPoE.cli.export_paths import get_content_path
from PyPoE.game import schemas as specification
from PyPoE.game.formats import dat
from PyPoE.game.formats.table_paths import find_table, table_is_64bit, table_key
from PyPoE.game.storage.filesystem import FileSystem

__all__ = ["DatExportError"]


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
        dat_files = dict(self._iter_dat_files(args, prefix))
        args.files = list(dat_files)
        return dat_files

    def _iter_dat_files(self, args, prefix=""):
        path = get_content_path(args.spec.sequel)

        console(prefix + "Loading file system...")

        file_system = FileSystem(root_path=path)

        console(prefix + "Reading .dat files")

        found = False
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

            found = True
            yield name, df

        if not found:
            raise DatExportError(
                "No tables found under %s for: %s" % (file_system.root_path, ", ".join(args.files))
            )
