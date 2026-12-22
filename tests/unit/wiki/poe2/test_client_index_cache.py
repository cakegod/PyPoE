"""Client index cache keys cover every projection dependency."""

import hashlib
import json
lazy from pathlib import Path

lazy import pytest

from pypoe.game.source.builds import PatchVersion
from pypoe.wiki.release import client_index

from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text


@pytest.mark.shared_native("cache.client_index.client_key")
@pytest.mark.usefixtures("check_native_calls")
def test_client_index_key_tracks_support_and_release_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch = PatchVersion("1.0.0.5.2")
    root = tmp_path / "data"
    bundles = root / "Bundles2"
    bundles.mkdir(parents=True)
    files = {}
    for name in ("_.index.bin", "Tiny.bundle.bin"):
        data = b"test"
        _write_bytes(bundles / name, data)
        files["Bundles2/" + name] = {
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    _write_text(
        root / "manifest.json",
        json.dumps({"patch": patch.value, "tables": {}, "files": files}),
        encoding="utf-8",
    )

    package = tmp_path / "PyPoE"
    sources = {
        package / "export" / "draft.py": "value = 1\n",
        package / "game" / "source.py": "value = 1\n",
        package / "wiki" / "release" / "indexes.py": "value = 1\n",
        package / "wiki" / "release" / "client_index.py": "value = 1\n",
        package / "resources" / "poe2" / "data.json": "{}\n",
        package / "support" / "murmur2.py": "value = 1\n",
    }
    for path, text in sources.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_text(path, text, encoding="utf-8")
    monkeypatch.setattr(
        client_index, "__file__", str(package / "wiki" / "release" / "client_index.py")
    )

    original = client_index.client_key(root, patch)
    assert original is not None
    assert original == client_index.client_key(root, patch)

    _write_text(package / "support" / "murmur2.py", "value = 222\n", encoding="utf-8")
    changed_support = client_index.client_key(root, patch)
    assert changed_support is not None
    assert changed_support != original

    _write_text(package / "wiki" / "release" / "indexes.py", "value = 22222\n", encoding="utf-8")

    changed_release = client_index.client_key(root, patch)
    assert changed_release is not None
    assert changed_release != changed_support
