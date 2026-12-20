"""Small independent pixel indexes for the PNG originals in local reports."""

from pathlib import Path
lazy from collections.abc import Mapping

from pypoe.support.file_version import file_version
from pypoe.wiki import artwork
from pypoe.wiki.images import file_name as artwork_file_name
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.indexes import digest, read, store


class PreviewImages:
    key: str
    name: str
    entries: dict[str, artwork.PixelHashes]
    dirty: bool

    def __init__(self, build: Path) -> None:
        self.key = digest(
            (
                str(build.resolve()),
                file_version(Path(artwork.__file__)),
                file_version(Path(__file__)),
            )
        )
        self.name = "pixels-" + self.key
        self.entries = read(self.name, self.key, dict[str, artwork.PixelHashes]) or {}
        self.dirty = False

    def read(self, folder: Path, row: Mapping[str, object]) -> artwork.PixelHashes:
        """A changed path, version or expected digest must pass validation again.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        raw_name = row.get("name")
        if not isinstance(raw_name, str):
            msg = "Unsafe preview image"
            invalid_value(msg)
        name = artwork_file_name(raw_name)
        path = folder / "images" / name
        if name != raw_name or any(p.is_symlink() for p in (folder, path.parent, path)):
            msg = "Unsafe preview image"
            raise ValueError(msg)
        version = file_version(path)
        key = digest((str(path.absolute()), version, row.get("sha256"), row.get("sha1")))
        if key in self.entries:
            return self.entries[key]
        facts = artwork.pixel_hashes(artwork.read_image(folder, row))
        if version != file_version(path):
            msg = "Image changed during comparison"
            raise ValueError(msg)
        self.entries[key] = facts
        self.dirty = True
        return facts

    def save(self) -> None:
        if self.dirty:
            store(self.name, self.key, self.entries)
            self.dirty = False
