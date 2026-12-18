"""Client index cache keys cover every projection dependency."""

import hashlib
import json
from pathlib import Path

import pytest

from PyPoE.game.source.builds import PatchVersion
from PyPoE.wiki.release import client_index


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
        _ = (bundles / name).write_bytes(data)
        files["Bundles2/" + name] = {
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    _ = (root / "manifest.json").write_text(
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
        _ = path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(
        client_index, "__file__", str(package / "wiki" / "release" / "client_index.py")
    )

    original = client_index.client_key(root, patch)
    assert original is not None
    assert original == client_index.client_key(root, patch)

    _ = (package / "support" / "murmur2.py").write_text("value = 222\n", encoding="utf-8")
    changed_support = client_index.client_key(root, patch)
    assert changed_support is not None
    assert changed_support != original

    _ = (package / "wiki" / "release" / "indexes.py").write_text(
        "value = 22222\n", encoding="utf-8"
    )

    changed_release = client_index.client_key(root, patch)
    assert changed_release is not None
    assert changed_release != changed_support
