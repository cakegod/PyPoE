"""A game installation, its table schema and language for one operation."""

from dataclasses import dataclass

from PyPoE.poe.file.dat import DatFile, DatReader, RelationalReader, dat_file_paths
from PyPoE.poe.file.file_system import FileSystem
from PyPoE.poe.file.specification.fields import Specification


@dataclass(frozen=True, slots=True)
class GameData:
    """Share one filesystem and schema across raw, relational and translated reads."""

    file_system: FileSystem
    specification: Specification
    language: str = "English"

    def read_table(self, name: str) -> DatReader:
        """Read a single 64-bit table without following references to other tables."""
        for path in dat_file_paths(
            name, sequel=self.specification.sequel, language=self.language, x64=True
        ):
            try:
                raw = self.file_system.get_file(path)
            except FileNotFoundError:
                continue
            table = DatFile(path.rsplit("/", 1)[-1], self.specification)
            return table.read(raw, use_dat_value=False, x64=True)
        raise FileNotFoundError(f'No data file found for "{name}"')

    def relational_reader(self, files=(), *, language: str | None = None) -> RelationalReader:
        """Create a reader with its own relationship cache for the selected language."""
        return RelationalReader(
            path_or_file_system=self.file_system,
            files=files,
            read_options={"use_dat_value": False, "auto_build_index": True, "x64": True},
            specification=self.specification,
            language=language or self.language,
        )
