"""Read missing files from the same official CDN index as a local build."""

import struct
from pathlib import Path

from PyPoE.game.source.fetch import download
from PyPoE.game.source.manifest import bundle_path
from PyPoE.game.storage.bundle import FileRecord
from PyPoE.game.storage.filesystem import FileSystem


class CdnFileSystem(FileSystem):
    """Use local files first; fetch only needed bundles into temporary storage."""

    temp: Path
    cdn: str | None
    fallback: Path | None

    def __init__(
        self, root: Path, temp: Path, cdn: str | None, *, fallback: Path | None = None
    ) -> None:
        super().__init__(root_path=str(root), sparse_lookup=True)
        self.temp = temp
        self.cdn = cdn
        self.fallback = fallback
        if self.index is None:
            msg = "Gem packages need the pinned build's Bundles2 index"
            raise ValueError(msg)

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
                    if not self._read_bundle(record, local) and not (
                        self.fallback
                        and self._read_bundle(record, self.fallback / "Bundles2" / relative)
                    ):
                        local = self.temp / relative
                        if not self._read_bundle(record, local):
                            if self.cdn is None:
                                msg = f"Missing local artwork bundle {relative}. Use --allow-download to fetch it."
                                raise FileNotFoundError(msg)
                            local.unlink(missing_ok=True)
                            local.parent.mkdir(parents=True, exist_ok=True)
                            download(self.cdn + "/" + relative.as_posix(), local)
                            try:
                                record.bundle.read(str(local), decompress=False)
                            except (OSError, ValueError, struct.error):
                                local.unlink(missing_ok=True)
                                raise
        return super().get_file(path)
