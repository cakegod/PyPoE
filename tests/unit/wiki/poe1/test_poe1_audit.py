"""A capture can prove absence only on the site that supplied every revision."""

from typing import TYPE_CHECKING

import msgspec
import pytest

from pypoe.cli.frontend import main_cli
from pypoe.wiki import audit
from pypoe.wiki.api import Snapshot
from pypoe.wiki.sites import DEFAULT_WIKI_CACHE, POE1, POE2
from pypoe.wiki.snapshot import SnapshotWiki
from tests.conftest import write_bytes
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator
    from pathlib import Path

    from pypoe.wiki.sites import Site


class _SessionDouble:
    closed: bool

    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _AuditDouble:
    site: Site
    title_limit: int
    list_limit: int
    session: _SessionDouble
    edits_enabled: bool

    def __init__(self, *, site: Site = POE1) -> None:
        self.site = site
        self.title_limit = 50
        self.list_limit = 500
        self.session = _SessionDouble()
        self.login_calls: list[tuple[str, str]] = []
        self.edits_enabled = False

    @staticmethod
    def listings(kind: str, **values: str | int) -> Iterator[dict[str, object]]:
        del kind, values
        return iter(())

    def login_reader(self, username: str, password: str) -> frozenset[str]:
        self.login_calls.append((username, password))
        return frozenset()

    def enable_edits(self) -> None:
        self.edits_enabled = True


def _read_report(path: Path) -> dict[str, object]:
    return msgspec.json.decode(path.read_bytes(), type=dict[str, object])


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
@pytest.mark.shared_native
def test_review_checks_the_poe1_identity_without_imposing_a_poe2_gem_layout(
    native: Native | None, namespace: int, text: str, topic: str, gap: str
) -> None:
    assert audit.review(Snapshot("Page", 1, 2, text, "now", namespace), POE1) == audit.Review(
        topic, (gap,)
    )
    if native is not None:
        assert native("audit.review", 1, Snapshot("Page", 1, 2, text, "now", namespace)) == [
            topic,
            [gap],
            "",
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("audit_cli")
def test_audit_identifies_masteries_and_rejects_relabelled_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = _AuditDouble(site=POE1)
    master = Snapshot("Mastery:Focus", 1, 2, "{{Mastery|id=Focus}} {{Todo}}", "now", 10000)
    capture_calls: list[tuple[object, Path, Iterable[int]]] = []

    def capture(
        source: object, cache: Path, namespaces: Iterable[int], **_kwargs: object
    ) -> Iterator[Snapshot]:
        capture_calls.append((source, cache, namespaces))
        return iter([master])

    def api_for(_game: int) -> _AuditDouble:
        return api

    monkeypatch.setattr(audit, "WikiAPI", api_for)
    monkeypatch.setattr(audit, "import_wiki", capture)
    monkeypatch.setenv("PYPOE_READ_USER", "Other@Bot")
    monkeypatch.setenv("PYPOE1_READ_USER", "One@Bot")
    monkeypatch.setenv("PYPOE1_READ_PASSWORD", "test-only")
    folder = tmp_path / "saved"
    args = ["wiki", "audit", "--game", "1"]
    assert main_cli([*args, "--live", "--login-reader", "--output-dir", str(folder)]) == 0
    assert api.login_calls == [("One@Bot", "test-only")]
    assert not api.edits_enabled
    assert api.session.closed
    assert capture_calls[-1][2] == POE1.namespaces
    assert _read_report(folder / "issues.jsonl")["url"] == POE1.origin + "/wiki/Mastery:Focus"
    stats = _read_report(folder / "report.json")
    assert stats["wiki"] == POE1.api
    assert stats["topics"] == {"masteries": 1}
    assert stats["namespaces"] == {"Mastery": 1}

    source = folder / "pages.jsonl.gz"
    absent = "Mastery:Missing"
    page = SnapshotWiki.open(source, POE1).snapshots([absent])[absent]
    assert page
    assert page.missing
    with pytest.raises(ValueError, match=POE2.domain):
        pytest.fail(str(SnapshotWiki.open(source, POE2)))

    def unexpected_wiki(_game: int) -> object:
        raise AssertionError("Unexpected wiki connection")

    monkeypatch.setattr(audit, "WikiAPI", unexpected_wiki)
    flags = ["--offline", "--wiki-snapshot", str(source), "--output-dir"]
    assert main_cli([*args, *flags, str(tmp_path / "import")]) == 0
    replay = SnapshotWiki.open(tmp_path / "import" / source.name, POE1)
    assert replay.snapshots([absent])[absent] is None
    assert main_cli(["wiki", "audit", *flags, str(tmp_path / "wrong")]) == 1
    assert not (tmp_path / "wrong" / source.name).exists()
    write_bytes(source, source.read_bytes() + b" ")
    assert main_cli([*args, *flags, str(tmp_path / "changed")]) == 1
    assert not (tmp_path / "changed" / source.name).exists()


@pytest.mark.shared_native
def test_poe1_cache_path_keeps_explicit_and_namespaces_default(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    explicit = tmp_path / "explicit.sqlite3"
    assert POE1.cache_path(explicit) == explicit
    assert POE2.cache_path(explicit) == explicit
    assert (
        POE1.cache_path(DEFAULT_WIKI_CACHE)
        == POE1.state(DEFAULT_WIKI_CACHE.parent) / DEFAULT_WIKI_CACHE.name
    )
    assert POE2.cache_path(DEFAULT_WIKI_CACHE) == DEFAULT_WIKI_CACHE
    if native is not None:
        assert native("site.cache", [str(explicit), str(DEFAULT_WIKI_CACHE)]) == [
            [str(site.cache_path(path)) for path in (explicit, DEFAULT_WIKI_CACHE)]
            for site in (POE1, POE2)
        ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("audit_cli")
def test_poe1_audit_preserves_explicit_cache_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = _AuditDouble(site=POE1)
    master = Snapshot("Mastery:Focus", 1, 2, "{{Mastery|id=Focus}}", "now", 10000)
    capture_calls: list[tuple[object, Path, Iterable[int]]] = []

    def capture(
        source: object, cache: Path, namespaces: Iterable[int], **_kwargs: object
    ) -> Iterator[Snapshot]:
        capture_calls.append((source, cache, namespaces))
        return iter([master])

    def api_for(_game: int) -> _AuditDouble:
        return api

    monkeypatch.setattr(audit, "WikiAPI", api_for)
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
    assert capture_calls[-1][1] == cache
    assert not (tmp_path / "poewiki.net").exists()
