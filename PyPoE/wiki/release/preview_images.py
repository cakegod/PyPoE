"""Small independent pixel indexes for the PNG originals in local reports."""

from pathlib import Path

from PyPoE.support.file_version import file_version
from PyPoE.wiki import artwork
from PyPoE.wiki.release.indexes import _digest, _read, _store


class PreviewImages:
    def __init__(self, build: Path) -> None:
        self.key = _digest(
            (
                str(build.resolve()),
                file_version(Path(artwork.__file__)),
                file_version(Path(__file__)),
            )
        )
        self.name = "pixels-" + self.key
        self.entries = _read(self.name, self.key, dict[str, artwork.PixelHashes]) or {}
        self.dirty = False

    def read(self, folder: Path, row: dict) -> artwork.PixelHashes:
        """A changed path, version or expected digest must pass validation again."""
        name = artwork.file_name(row["name"])
        path = folder / "images" / name
        if name != row["name"] or any(p.is_symlink() for p in (folder, path.parent, path)):
            msg = "Unsafe preview image"
            raise ValueError(msg)
        version = file_version(path)
        key = _digest((str(path.absolute()), version, row["sha256"], row["sha1"]))
        if key in self.entries:
            return self.entries[key]
        facts = artwork.pixel_hashes(artwork.read_image(folder, row))
        if version != file_version(path):
            msg = "Image changed during comparison"
            raise ValueError(msg)
        self.entries[key] = facts
        self.dirty = True
        return facts

    def save(self):
        if self.dirty:
            _store(self.name, self.key, self.entries)
            self.dirty = False
