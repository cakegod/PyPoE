"""Read missing files from the same official CDN index as a local build."""

import struct
from pathlib import Path

from PyPoE.game.source.fetch import download
from PyPoE.game.source.manifest import bundle_path
from PyPoE.game.storage.bundle import FileRecord
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.support.atomic import atomic_output


class CdnFileSystem(FileSystem):
    """Use local files first; fetch only needed bundles into temporary storage."""

    def __init__(self, root: Path, temp: Path, cdn: str | None) -> None:
        super().__init__(root_path=str(root), sparse_lookup=True)
        self.temp = temp
        self.cdn = cdn
        if self.index is None:
            raise ValueError("Gem packages need the pinned build's Bundles2 index")

    def _read_bundle(self, record: FileRecord, local: Path) -> bool:
        if not local.is_file() or local.stat().st_size == 0:
            return False
        try:
            record.bundle.read(str(local), decompress=False)
        except (OSError, ValueError, struct.error):
            return False
        return record.bundle.contents is not None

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
                    if not self._read_bundle(record, local):
                        local = self.temp / relative
                        if not self._read_bundle(record, local):
                            if self.cdn is None:
                                raise FileNotFoundError(
                                    f"Missing local artwork bundle {relative}. Use --allow-download to fetch it."
                                )
                            local.unlink(missing_ok=True)
                            local.parent.mkdir(parents=True, exist_ok=True)
                            with atomic_output(local) as temporary:
                                download(self.cdn + "/" + relative.as_posix(), temporary)
                            try:
                                record.bundle.read(str(local), decompress=False)
                            except (OSError, ValueError, struct.error):
                                local.unlink(missing_ok=True)
                                raise
        return super().get_file(path)
