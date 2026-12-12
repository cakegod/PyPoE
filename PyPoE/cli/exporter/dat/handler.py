"""Select and stream raw game tables to a DAT export format."""

from PyPoE.cli.core import Msg, console
from PyPoE.cli.exporter.settings import command_config
from PyPoE.cli.exporter.util import open_game_data


def select_tables(specification, requested):
    if requested is None:
        return list(specification)

    names = set()
    for name in requested:
        if not name.endswith(".dat"):
            name += ".dat"
        if name in specification:
            names.add(name)
        else:
            console(f'.dat file "{name}" is not in specification. Removing.', msg=Msg.error)
    return sorted(names)


class DatExportHandler:
    def add_default_arguments(self, parser):
        parser.set_defaults(func=self.handle)
        parser.add_argument("--files", "--file", help=".dat files to export", nargs="*")
        parser.add_argument("-lang", "--language", help="Language subdirectory to use")

    def read_tables(self, args):
        from tqdm import tqdm

        console("Loading file system...")
        game = open_game_data(command_config(args), language=args.language)
        names = select_tables(game.specification, args.files)
        console("Reading .dat files")
        for name in tqdm(names, disable=args.quiet):
            try:
                reader = game.read_table(name)
            except FileNotFoundError:
                console(f'Skipping "{name}" (missing)', msg=Msg.warning)
                continue
            yield name, reader
