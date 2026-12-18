"""A capture can prove absence only on the site that supplied every revision."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.wiki import audit
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.sites import POE1, POE2
from PyPoE.wiki.snapshot import SnapshotWiki


@pytest.mark.parametrize(
    ("namespace", "text", "topic", "gap"),
    [
        (10010, "{{Skill|id=NotASkill}}", "skills", "skill_id"),
        (10006, "{{Monster|id=NotMetadata}}", "monsters", "metadata_id"),
        (10000, "{{Mastery|name=Cold}}", "masteries", "id"),
        (0, "{{Incursion room|name=Room}}", "incursion", "id"),
        (
            10016,
            "{{Item|metadata_id=Metadata/Old|release_version=1|class_id=Map}}",
            "maps",
            "map_series",
        ),
        (
            0,
            "{{Item|metadata_id=Metadata/New|release_version=2|class_id=MapKey}}",
            "maps",
            "map_series",
        ),
        (
            0,
            "{{Item|base_item_id=Metadata/Gem|release_version=3|class_id=Active Skill Gem}}",
            "gems",
            "skill_id",
        ),
    ],
)
def test_review_checks_the_poe1_identity_without_imposing_a_poe2_gem_layout(
    namespace: int, text: str, topic: str, gap: str
) -> None:
    assert audit.review(Snapshot("Page", 1, 2, text, "now", namespace), POE1) == audit.Review(
        topic, (gap,)
    )


def test_audit_identifies_masteries_and_rejects_relabelled_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = Mock(site=POE1, title_limit=50, list_limit=500)
    api.listings.return_value = []
    master = Snapshot("Mastery:Focus", 1, 2, "{{Mastery|id=Focus}} {{Todo}}", "now", 10000)
    capture = Mock(return_value=iter([master]))
    monkeypatch.setattr(audit, "WikiAPI", lambda game: api)
    monkeypatch.setattr(audit, "import_wiki", capture)
    monkeypatch.setenv("PYPOE_READ_USER", "Other@Bot")
    monkeypatch.setenv("PYPOE1_READ_USER", "One@Bot")
    monkeypatch.setenv("PYPOE1_READ_PASSWORD", "test-only")
    folder = tmp_path / "saved"
    args = ["wiki", "audit", "--game", "1"]
    assert main_cli([*args, "--live", "--login-reader", "--output-dir", str(folder)]) == 0
    api.login_reader.assert_called_once_with("One@Bot", "test-only")
    api.enable_edits.assert_not_called()
    api.session.close.assert_called_once()
    assert capture.call_args.args[2] == POE1.namespaces
    assert (
        json.loads((folder / "issues.jsonl").read_text())["url"]
        == POE1.origin + "/wiki/Mastery:Focus"
    )
    stats = json.loads((folder / "report.json").read_text())
    assert stats["wiki"] == POE1.api
    assert stats["topics"] == {"masteries": 1}
    assert stats["namespaces"] == {"Mastery": 1}

    source = folder / "pages.jsonl.gz"
    absent = "Mastery:Missing"
    page = SnapshotWiki.open(source, POE1).snapshots([absent])[absent]
    assert page
    assert page.missing
    with pytest.raises(ValueError, match=POE2.domain):
        SnapshotWiki.open(source, POE2)

    monkeypatch.setattr(audit, "WikiAPI", lambda game: pytest.fail("Unexpected wiki connection"))
    flags = ["--offline", "--wiki-snapshot", str(source), "--output-dir"]
    assert main_cli([*args, *flags, str(tmp_path / "import")]) == 0
    replay = SnapshotWiki.open(tmp_path / "import" / source.name, POE1)
    assert replay.snapshots([absent])[absent] is None
    assert main_cli(["wiki", "audit", *flags, str(tmp_path / "wrong")]) == 1
    assert not (tmp_path / "wrong" / source.name).exists()
    source.write_bytes(source.read_bytes() + b" ")
    assert main_cli([*args, *flags, str(tmp_path / "changed")]) == 1
    assert not (tmp_path / "changed" / source.name).exists()


def test_poe1_cache_path_keeps_explicit_and_namespaces_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyPoE.wiki.sites import DEFAULT_WIKI_CACHE

    monkeypatch.chdir(tmp_path)
    explicit = tmp_path / "explicit.sqlite3"
    assert POE1.cache_path(explicit) == explicit
    assert POE2.cache_path(explicit) == explicit
    assert (
        POE1.cache_path(DEFAULT_WIKI_CACHE)
        == POE1.state(DEFAULT_WIKI_CACHE.parent) / DEFAULT_WIKI_CACHE.name
    )
    assert POE2.cache_path(DEFAULT_WIKI_CACHE) == DEFAULT_WIKI_CACHE


def test_poe1_audit_preserves_explicit_cache_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = Mock(site=POE1, title_limit=50, list_limit=500)
    api.listings.return_value = []
    master = Snapshot("Mastery:Focus", 1, 2, "{{Mastery|id=Focus}}", "now", 10000)
    capture = Mock(return_value=iter([master]))
    monkeypatch.setattr(audit, "WikiAPI", lambda game: api)
    monkeypatch.setattr(audit, "import_wiki", capture)
    cache = tmp_path / "custom-cache.sqlite3"
    folder = tmp_path / "audit"
    assert (
        main_cli(
            [
                "wiki",
                "audit",
                "--game",
                "1",
                "--live",
                "--cache-file",
                str(cache),
                "--output-dir",
                str(folder),
            ]
        )
        == 0
    )
    assert capture.call_args.args[1] == cache
    assert not (tmp_path / "poewiki.net").exists()
