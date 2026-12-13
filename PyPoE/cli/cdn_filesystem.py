"""Read missing files from the same official CDN index as a local build."""

from pathlib import Path

from PyPoE.game.source.fetch import download
from PyPoE.game.source.manifest import bundle_path
from PyPoE.game.storage.filesystem import FileSystem


class CdnFileSystem(FileSystem):
    """Use local files first; fetch only needed bundles into temporary storage."""

    def __init__(self, root: Path, temp: Path, cdn: str) -> None:
        super().__init__(root_path=str(root), sparse_lookup=True)
        self.temp = temp
        self.cdn = cdn
        if self.index is None:
            raise ValueError("Gem packages need the pinned build's Bundles2 index")

    def get_file(self, path: str) -> bytes:
        if self.index is not None:
            try:
                record = self.index.get_file_record(path)
            except FileNotFoundError:
                pass
            else:
                if record.bundle.contents is None and not self.ggpk:
                    relative = bundle_path(record.bundle.file_name)
                    local = Path(self.root_path, "Bundles2") / relative
                    if not local.is_file():
                        local = self.temp / relative
                        if not local.is_file():
                            download(self.cdn + "/" + relative.as_posix(), local)
                        record.bundle.read(str(local), decompress=False)
        return super().get_file(path)

    def dds(self, path: str) -> bytes:
        seen = set()
        while path.casefold() not in seen:
            seen.add(path.casefold())
            data = self.get_file(path)
            if data[:1] != b"*":
                return self.extract_dds(data)
            path = data[1:].decode("utf-8")
        raise ValueError(f"Cyclic DDS alias: {path}")
