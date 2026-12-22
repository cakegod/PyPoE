import json
lazy from pathlib import Path

import pytest

from pypoe.wiki.release.journal import JournalEntry
from pypoe.wiki.release.report import ComparisonReport
from pypoe.wiki.sites import POE2
lazy from tests._native import Native

BUILD = "1.0.0.1"
GAME = 2
HISTORICAL = 2
PAGE_ID = 12
REVISION = 3
SAVED = 4
SUBMITTED = 5
LEGACY_SUBMITTED = 7


def _row(directory: Path) -> dict[str, object]:
    return {
        "wiki": POE2.api,
        "game": 2,
        "site": POE2.api,
        "build": BUILD,
        "run_id": directory.name,
        "mode": "preview",
        "completed": True,
        "language": "English",
        "data_dir": str(directory.parent),
        "cache_file": str(directory.parent / "cache"),
        "create": False,
        "allow_download": False,
        "fields": ["name"],
        "modules": [],
        "topics": ["mods"],
        "counts": {"mods": {"current": 1}, "items": {"historical": 2}},
        "bundle_index_sha256": "a" * 64,
        "artwork_sources": {"Page": {"page": "Page"}},
    }


def _directory(tmp_path: Path) -> Path:
    return tmp_path / BUILD / "run-a"


@pytest.mark.shared_native
def test_comparison_report_exposes_typed_details_and_preserves_row(
    native: Native | None, tmp_path: Path
) -> None:
    directory = _directory(tmp_path)
    row = _row(directory)
    report = ComparisonReport(row)

    assert dict(report) == row
    assert report["run_id"] == directory.name
    assert json.loads(json.dumps(dict(report))) == row

    details = report.details
    assert details.game == GAME
    assert details.site == POE2.api
    assert details.build == BUILD
    assert details.mode == "preview"
    assert details.completed is True
    assert details.topics == ("mods",)
    assert details.counts == {"mods": {"current": 1}, "items": {"historical": 2}}
    assert details.artwork_sources() == {"Page": {"page": "Page"}}
    historical, current = report.preview_expected()
    assert historical == HISTORICAL
    assert current["mods"] == 1

    if native is not None:
        assert native("report.details", row) == [row, HISTORICAL, current]
        row["scope"] = "named"
        assert native("report.details", row) == [row, HISTORICAL, current]
    row["scope"] = "named"
    assert report.details.scope == "named"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"run_id": "other"}, "different run"),
        ({"mode": "publish"}, "Expected a release preview report"),
        ({"counts": {"mods": {"update": -1}}}, "Invalid comparison counts"),
        ({"topics": ["mods", " "]}, "Invalid comparison topics"),
        ({"series_id": "  "}, "Invalid map series ID"),
    ],
)
@pytest.mark.shared_native
def test_comparison_report_rejects_malformed_envelopes(
    native: Native | None, tmp_path: Path, change: dict[str, object], message: str
) -> None:
    directory = _directory(tmp_path)
    row = _row(directory) | change
    with pytest.raises(ValueError, match=message):
        _ = ComparisonReport(row).validate(directory, "preview")
    if native is not None:
        assert message in native.reject("report.validate", row, str(directory), "preview")


@pytest.mark.parametrize(
    "change",
    [
        {"create": 1},
        {"data_dir": 1},
        {"cache_file": None},
        {"fields": "name"},
        {"modules": ["mods", 1]},
        {"allow_download": 1},
        {"series_id": 1},
        {"scope": 1},
        {"game": True},
        {"build": 1},
    ],
)
@pytest.mark.shared_native
def test_comparison_report_rejects_invalid_approval_settings(
    native: Native | None, tmp_path: Path, change: dict[str, object]
) -> None:
    directory = _directory(tmp_path)
    report = ComparisonReport(_row(directory) | change)
    with pytest.raises(ValueError, match=r"Approval report has invalid comparison settings\."):
        _ = report.approval_settings()
    if native is not None:
        assert "Approval report has invalid comparison settings." in native.reject(
            "report.settings", _row(directory) | change
        )


@pytest.mark.shared_native
def test_comparison_report_builds_context_and_approval_settings(
    native: Native | None, tmp_path: Path
) -> None:
    directory = _directory(tmp_path)
    report = ComparisonReport(_row(directory))

    assert report.validate(directory, None) == "preview"
    context = report.context(directory)
    assert context.game == GAME
    assert context.site == POE2.api
    assert context.build == BUILD
    assert context.scope is None
    assert context.bundle_index_sha256 == "a" * 64
    assert context.run_id == directory.name

    settings = report.approval_settings()
    assert settings.game == GAME
    assert settings.build == BUILD
    assert settings.data_dir == str(directory.parent)
    assert settings.cache_file == str(directory.parent / "cache")
    assert settings.create is False
    assert settings.allow_download is False
    assert settings.fields == ("name",)
    assert settings.modules == ()
    assert settings.series_id is None
    assert settings.scope is None
    if native is not None:
        row = _row(directory)
        assert native("report.validate", row, str(directory), None) == "preview"
        assert native("report.context", row, str(directory)) == [
            GAME,
            POE2.api,
            BUILD,
            None,
            "a" * 64,
            directory.name,
        ]
        assert native("report.settings", row) == [
            GAME,
            BUILD,
            str(directory.parent),
            str(directory.parent / "cache"),
            False,
            False,
            ["name"],
            [],
            None,
            None,
        ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"completed": False}, "live comparison"),
        ({"mode": "verify"}, "live comparison"),
        ({"snapshot": "run"}, "live comparison"),
        ({"language": "German"}, "live comparison"),
        ({"bundle_index_sha256": "bad"}, "live comparison"),
        ({"site": "wrong"}, "supported wiki"),
    ],
)
@pytest.mark.shared_native
def test_comparison_report_rejects_invalid_context(
    native: Native | None, tmp_path: Path, change: dict[str, object], message: str
) -> None:
    directory = _directory(tmp_path)
    report = ComparisonReport(_row(directory) | change)
    with pytest.raises(ValueError, match=message):
        _ = report.context(directory)
    if native is not None:
        assert message in native.reject("report.context", _row(directory) | change, str(directory))


@pytest.mark.shared_native
def test_journal_entry_preserves_mapping_and_exposes_validated_fields(
    native: Native | None,
) -> None:
    row: dict[str, object] = {
        "topic": "mods",
        "title": "A",
        "page_id": 12,
        "revision": 3,
        "model": "wikitext",
        "before": "b" * 64,
        "after": "a" * 64,
        "saved": None,
        "approval": "approval-digest",
        "run": "run-a",
        "extra": 1,
    }
    entry = JournalEntry(row)

    assert dict(entry) == row
    assert entry["saved"] is None
    assert "script_error" not in entry
    assert entry.topic == "mods"
    assert entry.title == "A"
    assert entry.page_id == PAGE_ID
    assert entry.revision == REVISION
    assert entry.model == "wikitext"
    assert entry.before == "b" * 64
    assert entry.after == "a" * 64
    assert entry.saved is None
    assert entry.saved_or_submitted is None

    updated = entry.with_values(saved=SAVED, submitted=SUBMITTED, status="verified")
    assert updated["saved"] == SAVED
    assert updated["extra"] == 1
    assert updated.saved == SAVED
    assert updated.saved_or_submitted == SAVED
    assert updated.status == "verified"
    assert updated.to_row()["extra"] == 1

    cleared = updated.with_values(script_error=True).without("script_error")
    assert "script_error" not in cleared
    assert "saved" in cleared
    assert cleared["submitted"] == SUBMITTED
    assert "script_error" not in updated
    if native is not None:
        assert native("journal.entry", row, {}, []) == [row, None]
        assert native(
            "journal.entry", row, {"saved": SAVED, "submitted": SUBMITTED, "status": "verified"}, []
        ) == [dict(updated), SAVED]
        assert native(
            "journal.entry", dict(updated) | {"script_error": True}, {}, ["script_error"]
        ) == [dict(cleared), SAVED]
        for key in ("topic", "title", "page_id", "revision", "model", "before", "after", "saved"):
            assert native("journal.get", row, key) == row[key]


@pytest.mark.shared_native
def test_journal_entry_preserves_legacy_upload_rows(native: Native | None) -> None:
    entry = JournalEntry(
        {
            "topic": "artwork",
            "title": "File:Icon.png",
            "after": "a" * 64,
            "status": "attempted",
            "saved": None,
            "submitted": 7,
        }
    )
    assert entry.topic == "artwork"
    assert entry.title == "File:Icon.png"
    assert entry.after == "a" * 64
    assert entry.status == "attempted"
    assert entry.saved is None
    assert entry.saved_or_submitted == LEGACY_SUBMITTED
    with pytest.raises(ValueError, match="page_id"):
        _ = entry.page_id
    if native is not None:
        assert native("journal.entry", dict(entry), {}, []) == [dict(entry), LEGACY_SUBMITTED]
        assert "page_id" in native.reject("journal.get", dict(entry), "page_id")


@pytest.mark.parametrize(
    ("row", "attribute", "message"),
    [
        ({"title": "A"}, "topic", "topic"),
        ({"topic": 1, "title": "A"}, "topic", "topic"),
        ({"topic": "mods", "title": None}, "title", "title"),
        ({"topic": "mods", "title": "A", "page_id": True}, "page_id", "page_id"),
        ({"topic": "mods", "title": "A", "revision": "3"}, "revision", "revision"),
        ({"topic": "mods", "title": "A", "model": None}, "model", "model"),
        ({"topic": "mods", "title": "A", "before": 1}, "before", "before"),
        ({"topic": "mods", "title": "A", "after": None}, "after", "after"),
    ],
)
@pytest.mark.shared_native
def test_journal_entry_rejects_invalid_typed_fields(
    native: Native | None, row: dict[str, object], attribute: str, message: str
) -> None:
    entry = JournalEntry(row)
    with pytest.raises(ValueError, match=message):
        getattr(entry, attribute)
    if native is not None:
        assert message in native.reject("journal.get", row, attribute)
