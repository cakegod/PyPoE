"""A patch should cost one index request plus the distinct changed item pages."""

import json
from pathlib import Path
from typing import TYPE_CHECKING, cast

import msgspec
import pytest

from pypoe.export.options import BuilderOptions
from tools.release import fetch_unique_snapshot as snapshot
from tools.release import probe_unique_data as probe
lazy from tests._native import Native

from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections import Counter
    from collections.abc import Callable, Sequence

    from pypoe.game.formats.dat import DatRecord
    from pypoe.wiki.poe2.uniques import UniquesParser
    from tests.conftest import CliResult


def _record(**fields: object) -> DatRecord:
    return cast("DatRecord", cast("object", fields))


FIXTURES = Path(__file__).parent / "fixtures"
SEED = FIXTURES / "poe2db_uniques.json"
PAGE = (FIXTURES / "poe2db" / "page.html").read_text(encoding="utf-8")
STAMP = "2026-12-13T00:00:00+00:00"


def _json(raw: str | bytes) -> dict[str, object]:
    data = raw.encode() if isinstance(raw, str) else raw
    return msgspec.json.decode(data, type=dict[str, object])


def _uniques(data: dict[str, object]) -> list[dict[str, object]]:
    value = data.get("uniques")
    if not isinstance(value, list):
        raise TypeError("Expected a uniques list")
    return cast("list[dict[str, object]]", value)


def _card(
    name: str = "Test Unique", base: str = "Test Base", mod: str = "+(10—20) to maximum Mana"
) -> str:
    slug = name.replace(" ", "_").replace("'", "")
    return f"""
    <div class="col"><div><div>
      <a href="/us/{slug}"><span class="uniqueName">{name}</span>
      <span class="uniqueTypeLine">{base}</span></a>
    </div><div>Wands</div>
    <div class="requirements">Requires: Level 2, 14 Int</div>
    <div class="implicitMod">Grants Skill: Test Skill</div>
    <div class="explicitMod">{mod}</div></div></div>"""


def _index(*cards: str) -> str:
    return f"""<div class="tab-pane" id="WeaponUnique">
    <h5 class="card-header">Weapon Unique /{len(cards)}</h5>
    {"".join(cards)}</div>""" + "".join(
        f'<div class="tab-pane" id="{key}"><h5 class="card-header">{title} /0</h5></div>'
        for key, title in snapshot.SECTION_NAMES.items()
        if key != "WeaponUnique"
    )


@pytest.fixture
def capture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict[str, str], list[str]]:
    monkeypatch.setattr(snapshot, "SNAPSHOT", SEED)
    calls: list[str] = []
    pages = {snapshot.LIST_URL: _index(_card()), "https://poe2db.tw/us/Test_Unique": PAGE}

    def fetch(url: str, cache: object, delay: object) -> tuple[str, str]:
        del cache, delay
        calls.append(url)
        return pages[url], STAMP

    monkeypatch.setattr(snapshot, "fetch", fetch)
    return tmp_path / "candidate.json", pages, calls


def _refresh(out: Path, *args: str) -> None:
    snapshot.main(["--refresh", "--out", str(out), *args])


TWO = 2
THREE = 3
FOUR = 4


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_patch_adds_reworks_and_preserves_history_then_only_reads_index(
    capture: tuple[Path, dict[str, str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    out, pages, calls = capture
    original = _uniques(_json(SEED.read_bytes()))
    pages[snapshot.LIST_URL] = _index(_card(), _card("Widowhail"))
    # Another item with the same title but a different base must never win by order.
    pages["https://poe2db.tw/us/Test_Unique"] = PAGE.replace("Test Base", "Fists of Stone") + PAGE
    pages["https://poe2db.tw/us/Widowhail"] = PAGE.replace("Test Unique", "Widowhail")
    _refresh(out)

    first = out.read_bytes()
    result = _json(first)
    assert result["count"] == THREE
    assert result["list_cards"] == TWO
    assert result["fetched_at"] == STAMP
    assert result["unlisted"] == ["Atziri's Rule"]
    changed, unchanged, new = _uniques(result)
    assert unchanged == original[1]
    assert changed["base_item"] == "Test Base"
    assert changed["flavour_text"] == original[0]["flavour_text"]
    assert new["base_item"] == "Test Base"
    assert not new["flavour_text"]
    assert new["explicit_mods"] == ["+(10—20) to maximum Mana"]
    assert new["fetched_at"] == changed["fetched_at"] == STAMP
    report = capsys.readouterr().out
    assert "Added (1): Test Unique" in report
    assert "Changed (1): Widowhail" in report
    assert "Missing from index, retained (1): Atziri's Rule" in report
    assert calls == [snapshot.LIST_URL, new["source_url"], changed["source_url"]]

    calls.clear()
    _refresh(out)
    assert calls == [snapshot.LIST_URL]
    assert out.read_bytes() == first


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_reviewed_rename_and_spelling_alias_resolve_to_one_draft(
    capture: tuple[Path, dict[str, str], list[str]], exporter_cli: Callable[..., CliResult]
) -> None:
    out, pages, calls = capture
    pages[snapshot.LIST_URL] = _index(_card("Test Former").replace("Level 2", "Level 1"), _card())
    _refresh(out, "--alias", "Widowhail", "Test Unique", "--alias", "Test Former", "Test Unique")
    result = _json(out.read_bytes())
    assert result["count"] == TWO
    assert result["unlisted"] == ["Atziri's Rule"]
    assert not _uniques(result)[-1]["flavour_text"]  # Don't transfer old prose across titles.
    assert calls == [snapshot.LIST_URL, "https://poe2db.tw/us/Test_Unique"]
    _refresh(out)
    assert calls[-1] == snapshot.LIST_URL
    query = exporter_cli("unique", "find", "widow", "--unique-snapshot", out)
    assert query.returncode == 0
    assert query.stdout == "Test Unique\n"
    export = exporter_cli(
        "unique", "export", "widowhail", "Test Former", "Test Unique", "--unique-snapshot", out
    )
    assert export.returncode == 0
    assert export.stdout.count("{{Item") == 1
    assert "|name = Test Unique" in " ".join(export.stdout.split())


@pytest.mark.parametrize(
    ("html", "message"),
    [
        (_index(_card()).replace("/1<", "/2<"), "Incomplete PoE2DB section"),
        (_index(_card(), _card()), "Ambiguous PoE2DB"),
        (
            _index(_card().replace("/us/Test_Unique", "https://example.invalid/other")),
            "Unexpected PoE2DB",
        ),
        (_index(_card().replace("/us/Test_Unique", "/us/%2e%2e")), "Unexpected PoE2DB"),
        (_index(_card().replace("uniqueTypeLine", "unknown")), "Incomplete PoE2DB card"),
        (_index(_card().replace("/us/Test_Unique", "/us/Atziris_Rule")), "URL changed"),
        (_index(_card()).replace("ArmourUnique", "OtherTab"), "Missing PoE2DB sections"),
        (_index(_card()).replace("/1<", "/?<"), "Incomplete PoE2DB section"),
        (_index(_card()).replace("OtherUnique", "WeaponUnique"), "duplicate PoE2DB section"),
        (_index(_card()) + _card("Loose"), "outside normal cards"),
        (_index(_card()).replace("href=", "data-ref="), "Missing PoE2DB item link"),
        (
            _index(_card()).replace(
                "Cultivated Uniques /0</h5>",
                'Cultivated Uniques /1</h5><div class="col"><a class="UniqueItem" href="Absent_Yet"></a></div>',
            ),
            "unknown item",
        ),
        (_index(_card("Widowhail"), _card(mod="Different")), "different cards"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_incomplete_or_conflicting_index_leaves_candidate_untouched(
    capture: tuple[Path, dict[str, str], list[str]], html: str, message: str
) -> None:
    out, pages, calls = capture
    before = SEED.read_bytes()
    _write_bytes(out, before)
    pages[snapshot.LIST_URL] = html
    with pytest.raises(SystemExit, match=message):
        _refresh(out, "--alias", "Widowhail", "Test Unique")
    assert out.read_bytes() == before
    assert calls == [snapshot.LIST_URL]


@pytest.mark.parametrize(
    "detail",
    [
        PAGE + PAGE,
        PAGE.replace("Test Base", "Other Base"),
        PAGE.replace("Test Unique", "Wrong Name"),
        PAGE.replace("maximum Mana", "maximum Life"),
        PAGE.replace("Level 2", "Level 5"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_disputed_or_ambiguous_details_do_not_replace_candidate(
    capture: tuple[Path, dict[str, str], list[str]], detail: str
) -> None:
    out, pages, _ = capture
    before = SEED.read_bytes()
    _write_bytes(out, before)
    pages["https://poe2db.tw/us/Test_Unique"] = detail
    with pytest.raises(SystemExit, match="could not be parsed"):
        _refresh(out)
    assert out.read_bytes() == before


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_review_hold_cannot_be_overwritten_by_the_scraper(
    capture: tuple[Path, dict[str, str], list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    out, pages, calls = capture
    old = _json(SEED.read_bytes())
    _uniques(old)[0]["review_note"] = "Temporary official hotfix differs from source."
    _write_text(out, json.dumps(old))
    pages[snapshot.LIST_URL] = _index(_card("Widowhail"))
    _refresh(out)
    assert _uniques(_json(out.read_bytes())) == _uniques(old)
    assert calls == [snapshot.LIST_URL]
    assert "Held for manual review (1): Widowhail" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        snapshot.main(["--name", "Widowhail", "--out", str(out)])


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_refresh_requires_a_separate_output_before_fetch(
    capture: tuple[Path, dict[str, str], list[str]],
) -> None:
    _, _, calls = capture
    with pytest.raises(SystemExit):
        snapshot.main(["--refresh"])
    with pytest.raises(SystemExit):
        _refresh(SEED)
    for args in ([], ["--out", str(SEED)], ["--name", "Test Unique", "--out", str(SEED)]):
        with pytest.raises(SystemExit):
            snapshot.main(args)
    assert calls == []


@pytest.mark.parametrize(
    ("bad_field", "bad_value"),
    [
        ("explicit_mods", "wrong"),
        ("implicit_mods", [123]),
        ("flavour_text", []),
        ("drop_info", {}),
        ("is_corrupted", "false"),
        ("jewel_limit", True),
        ("jewel_limit", 0),
        ("jewel_limit", None),
    ],
)
@pytest.mark.shared_cli
def test_malformed_custom_snapshot_never_writes_a_draft(
    exporter_cli: Callable[..., CliResult], tmp_path: Path, bad_field: str, bad_value: object
) -> None:
    path = tmp_path / "custom.json"
    target = tmp_path / "draft.txt"
    data = _json(SEED.read_bytes())
    _uniques(data)[0][bad_field] = bad_value
    _write_text(path, json.dumps(data))
    result = exporter_cli("unique", "export", "Widowhail", "--unique-snapshot", path, "-o", target)
    assert result.returncode == 1
    assert bad_field in result.stderr
    assert not target.exists()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "   "),
        ("base_item", "\u2003"),
        ("class_id", "\t"),
        ("explicit_mods", ["Valid line", "  "]),
        ("implicit_mods", [""]),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_blank_later_row_is_rejected_before_refresh_or_split_export(
    capture: tuple[Path, dict[str, str], list[str]],
    exporter_cli: Callable[..., CliResult],
    field: str,
    value: object,
) -> None:
    out, _, calls = capture
    data = _json(SEED.read_bytes())
    _uniques(data)[1][field] = value
    before = json.dumps(data).encode()
    _write_bytes(out, before)
    drafts = out.parent / "drafts"
    drafts.mkdir()
    existing = drafts / "unique_Widowhail.txt"
    _write_text(existing, "manual edits")

    result = exporter_cli(
        "unique", "export", "--all", "--unique-snapshot", out, "--output-dir", drafts
    )
    assert result.returncode == 1
    assert not result.stdout
    assert "unique item 2" in result.stderr
    assert field in result.stderr
    assert list(drafts.iterdir()) == [existing]
    assert existing.read_text() == "manual edits"
    with pytest.raises(SystemExit, match="version 1"):
        _refresh(out)
    assert not calls
    assert out.read_bytes() == before


@pytest.mark.shared_cli
def test_empty_modifier_lists_and_absent_modifiers_are_valid(
    exporter_cli: Callable[..., CliResult], tmp_path: Path
) -> None:
    path = tmp_path / "custom.json"
    data = _json(SEED.read_bytes())
    row = _uniques(data)[0]
    removed = row.pop("implicit_mods")
    del removed
    row["explicit_mods"] = []
    _write_text(path, json.dumps(data))
    result = exporter_cli("unique", "export", "Widowhail", "--unique-snapshot", path)
    assert result.returncode == 0
    assert "|name = Widowhail" in result.stdout
    assert "|implicit" not in result.stdout
    assert "|explicit" not in result.stdout


@pytest.mark.parametrize(
    "aliases",
    [
        {"Widowhail": "Atziri's Rule"},
        {"WIDOWHAIL": "Widowhail"},
        {"Old": "Absent"},
        {"A": "B", "B": "A"},
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_bad_aliases_fail_before_fetch_or_export(
    capture: tuple[Path, dict[str, str], list[str]],
    aliases: dict[str, str],
    exporter_cli: Callable[..., CliResult],
) -> None:
    out, _, calls = capture
    before = _json(SEED.read_bytes())
    before["aliases"] = aliases
    _write_text(out, json.dumps(before))
    with pytest.raises(SystemExit, match="aliases"):
        _refresh(out)
    assert not calls
    assert exporter_cli("unique", "find", "--unique-snapshot", out).returncode == 1


@pytest.mark.shared_native
def test_stash_audit_resolves_display_names_without_treating_variants_as_drops(
    native: Native | None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from pypoe.wiki.poe2.uniques import UniquesParser

    stash_names = cast(
        "Callable[[Sequence[DatRecord], Sequence[DatRecord]], tuple[Counter[str], set[tuple[str, str]]]]",
        vars(probe)["_stash_names"],
    )
    compare = cast(
        "Callable[[UniquesParser, Counter[str], set[tuple[str, str]]], None]",
        vars(probe)["_compare"],
    )
    layout = [_record(WordsKey=key) for key in (0, 0, None, 1)]
    words = [
        _record(Text="Old Bow", Text2="Widowhail"),
        _record(Text="Stash only", Text2=""),
    ]
    names, renames = stash_names(layout, words)
    assert names == {"Widowhail": 2, "Stash only": 1}
    compare(UniquesParser(None, BuilderOptions(unique_file=SEED)), names, renames)
    report = capsys.readouterr().out
    assert "Exact matches: 1" in report
    assert "Stash only (1): Stash only" in report
    assert "Snapshot only (1): Atziri's Rule" in report
    assert "Multiple slots: Widowhail (2)" in report
    assert "Review name: Old Bow -> Widowhail" in report
    with pytest.raises(ValueError, match="WordsKey"):
        expect_result(stash_names([_record(WordsKey=-1)], words))
    if native is not None:
        assert native("unique.stash", str(SEED), layout, words) == [names, report]
        assert "WordsKey" in native.reject("unique.stash", str(SEED), [_record(WordsKey=-1)], words)


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("Ezomyte Tower Shields", "TowerShield"),
        ("Kalguuran Crest Shields", "CrestShield"),
        ("Targes", "Targe"),
        ("Shields", "Shield"),
    ],
)
@pytest.mark.shared_native
def test_shield_class_matches_the_client_after_the_split(
    native: Native | None, category: str, expected: str
) -> None:
    assert snapshot.category_class(category) == expected
    if native is not None:
        assert native("unique.class", category) == expected


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_old_index_capture_never_rolls_back_a_candidate(
    capture: tuple[Path, dict[str, str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    out, pages, _ = capture

    def old_fetch(url: str, *_args: object) -> tuple[str, str]:
        return pages[url], "2026-01-01T00:00:00Z"

    monkeypatch.setattr(snapshot, "fetch", old_fetch)
    with pytest.raises(SystemExit, match="predates"):
        _refresh(out)
    assert not out.exists()


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_failed_atomic_replacement_leaves_the_original(
    capture: tuple[Path, dict[str, str], list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    out, _, _ = capture
    before = SEED.read_bytes()
    _write_bytes(out, before)

    def interrupted(source: Path, dest: Path) -> None:
        assert source.parent.parent == dest.parent
        assert dest == out
        raise OSError("interrupted replacement")

    monkeypatch.setattr(Path, "replace", interrupted)
    with pytest.raises(OSError, match="interrupted"):
        _refresh(out)
    assert out.read_bytes() == before


@pytest.mark.parametrize(
    "case",
    [
        ("Drop disabled", "", "Drop disabled"),
        ("Dropped by Previous Boss", "", "Dropped by Previous Boss"),
        ("Drop disabled", "「Test Boss」Dropped by", "Dropped by Test Boss"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_reviewed_same_url_rename_keeps_drop_evidence_not_flavour(
    capture: tuple[Path, dict[str, str], list[str]],
    capsys: pytest.CaptureFixture[str],
    exporter_cli: Callable[..., CliResult],
    case: tuple[str, str, str],
) -> None:
    prior, detail, expected = case
    out, pages, _ = capture
    seed = _json(SEED.read_bytes())
    original = _uniques(seed)[0]
    original["drop_info"] = prior
    _write_text(out, json.dumps(seed))
    pages[snapshot.LIST_URL] = _index(_card().replace("/us/Test_Unique", "/us/Widowhail"))
    pages[cast("str", original["source_url"])] = PAGE.replace("「Test Boss」Dropped by", detail)
    _refresh(out, "--alias", "Widowhail", "Test Unique")

    result = _json(out.read_bytes())
    assert result["count"] == TWO
    assert result["aliases"] == {"Widowhail": "Test Unique"}
    renamed = _uniques(result)[-1]
    assert renamed["source_url"] == original["source_url"]
    assert renamed["drop_info"] == expected
    assert not renamed["flavour_text"]
    assert ("Review retained drop info: Test Unique" in capsys.readouterr().out) is (not detail)
    draft = exporter_cli("unique", "export", "Widowhail", "--unique-snapshot", out)
    assert draft.returncode == 0
    assert "|name = Test Unique" in draft.stdout
    assert "|flavour_text" not in draft.stdout
    if expected == "Drop disabled":
        assert "|drop_enabled = false" in draft.stdout
        assert "|drop_text" not in draft.stdout
    else:
        assert f"|drop_text = {expected}" in draft.stdout
        assert "|drop_enabled" not in draft.stdout


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_unlisted_needs_a_full_exact_popup_and_retains_drop_disabled(
    capture: tuple[Path, dict[str, str], list[str]], exporter_cli: Callable[..., CliResult]
) -> None:
    out, pages, calls = capture
    slug = "Rare_Bow"
    url = "https://poe2db.tw/us/" + slug
    pages[url] = PAGE
    with pytest.raises(SystemExit, match="could not be parsed"):
        _refresh(out, "--unlisted", "Rare Bow", slug)
    assert not out.exists()
    pages[url] = PAGE.replace("Test Unique", "Rare Bow").replace(
        "「Test Boss」Dropped by", "「Drop disabled」"
    )
    _refresh(out, "--unlisted", "Rare Bow", slug)
    result = _json(out.read_bytes())
    assert "Rare Bow" in cast("list[object]", result["unlisted"])
    assert result["count"] == FOUR
    draft = exporter_cli("unique", "export", "Rare Bow", "--unique-snapshot", out)
    assert draft.returncode == 0
    assert "|drop_enabled = false" in draft.stdout
    assert "drop_text" not in draft.stdout
    calls.clear()
    _refresh(out)
    assert calls == [snapshot.LIST_URL]
    assert _json(out.read_bytes()) == result


@pytest.mark.parametrize(
    "slug", ["Test_Unique", "../Foo", "https://example.invalid", "Atziris_Rule"]
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_unlisted_cannot_claim_another_url(
    capture: tuple[Path, dict[str, str], list[str]], slug: str
) -> None:
    out, _, calls = capture
    with pytest.raises(SystemExit):
        _refresh(out, "--unlisted", "Other", slug)
    assert calls == [snapshot.LIST_URL]
    assert not out.exists()


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_same_base_special_variant_is_not_the_normal_draft(
    capture: tuple[Path, dict[str, str], list[str]],
) -> None:
    out, pages, _ = capture
    special = PAGE.replace(
        "to maximum Mana</div>", 'to maximum Mana</div><div class="explicitMod">Raven-Touched</div>'
    )
    pages["https://poe2db.tw/us/Test_Unique"] = special + PAGE
    _refresh(out)
    assert _uniques(_json(out.read_bytes()))[-1]["explicit_mods"] == ["+(10—20) to maximum Mana"]


@pytest.mark.parametrize(
    ("field", "bad"),
    [("unlisted", "Wrong"), ("unlisted", ["Absent"]), ("fetched_at", "2000-01-01")],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_bad_provenance_never_replaces_a_candidate(
    capture: tuple[Path, dict[str, str], list[str]], field: str, bad: str
) -> None:
    out, _, calls = capture
    old = _json(SEED.read_bytes())
    old[field] = bad
    before = json.dumps(old).encode()
    _write_bytes(out, before)
    with pytest.raises(SystemExit):
        _refresh(out)
    assert not calls
    assert out.read_bytes() == before


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_refresh_rejects_bad_row_dates_and_duplicate_keys_before_fetch(
    capture: tuple[Path, dict[str, str], list[str]],
) -> None:
    out, _, calls = capture
    data = _json(SEED.read_bytes())
    _uniques(data)[0]["fetched_at"] = "2026-12-11"
    for text, reason in [
        (json.dumps(data), "timestamp"),
        ('{"uniques": [], "uniques": []}', "Duplicate JSON key"),
    ]:
        _write_text(out, text)
        with pytest.raises(SystemExit, match=reason):
            _refresh(out)
        assert not calls
        assert out.read_text() == text


@pytest.mark.parametrize("name", ["Widowhail", "Test Unique"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_stale_detail_cannot_replace_a_newer_named_capture(
    capture: tuple[Path, dict[str, str], list[str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
) -> None:
    out, pages, _ = capture
    seed = _json(SEED.read_bytes())
    # The detail is newer than the old index, but older than the last named capture.
    _uniques(seed)[0]["fetched_at"] = "2026-12-12T00:00:00Z"
    before = json.dumps(seed).encode()
    _write_bytes(out, before)
    pages[snapshot.LIST_URL] = _index(_card(name).replace("/us/Test_Unique", "/us/Widowhail"))
    pages["https://poe2db.tw/us/Widowhail"] = PAGE.replace("Test Unique", name)

    def dated_fetch(url: str, *_args: object) -> tuple[str, str]:
        stamp = STAMP if url == snapshot.LIST_URL else "2026-12-11T00:00:00Z"
        return pages[url], stamp

    monkeypatch.setattr(snapshot, "fetch", dated_fetch)
    alias = ["--alias", "Widowhail", name] if name != "Widowhail" else []
    with pytest.raises(SystemExit, match="could not be parsed"):
        _refresh(out, *alias)
    assert "item capture predates the snapshot" in capsys.readouterr().out
    assert out.read_bytes() == before


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_a_second_rename_updates_older_lookup_names(
    capture: tuple[Path, dict[str, str], list[str]],
) -> None:
    out, pages, _ = capture
    _refresh(out, "--alias", "Widowhail", "Test Unique")
    pages[snapshot.LIST_URL] = _index(_card("Third"))
    pages["https://poe2db.tw/us/Third"] = PAGE.replace("Test Unique", "Third")
    _refresh(out, "--alias", "Test Unique", "Third")
    result = _json(out.read_bytes())
    assert result["count"] == TWO
    assert result["aliases"] == {"Widowhail": "Third", "Test Unique": "Third"}


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_jewel_limit_and_corruption_are_not_modifier_lines(
    capture: tuple[Path, dict[str, str], list[str]], exporter_cli: Callable[..., CliResult]
) -> None:
    out, pages, _ = capture
    pages[snapshot.LIST_URL] = _index(_card().replace("Wands", "Jewels"))
    pages["https://poe2db.tw/us/Test_Unique"] = (
        PAGE.replace("Wands", "Jewels")
        .replace("Quality: +20%", "Limited To: 1")
        .replace(
            '<div class="FlavourText">',
            '<div class="corrupted">Corrupted</div><div class="FlavourText">',
        )
    )
    _refresh(out)
    draft = exporter_cli("unique", "export", "Test Unique", "--unique-snapshot", out)
    assert draft.returncode == 0
    assert "|jewel_limit = 1" in draft.stdout
    assert "|is_corrupted = true" in draft.stdout
    assert "|explicit2_text" not in draft.stdout


@pytest.mark.shared_native
@pytest.mark.usefixtures("refresh_backend")
def test_raw_rebuild_never_overwrites_a_reviewed_candidate(
    capture: tuple[Path, dict[str, str], list[str]],
) -> None:
    out, _, calls = capture
    saved = SEED.read_bytes()
    _write_bytes(out, saved)
    with pytest.raises(SystemExit):
        snapshot.main(["--out", str(out)])
    assert not calls
    assert out.read_bytes() == saved


@pytest.mark.shared_native
def test_base_audit_checks_the_pair_not_two_independent_names(
    native: Native | None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from pypoe.wiki.poe2.uniques import UniquesParser

    check_bases = cast(
        "Callable[[UniquesParser, Sequence[DatRecord], Sequence[DatRecord]], bool]",
        vars(probe)["_check_bases"],
    )
    snapshot_data = UniquesParser(None, BuilderOptions(unique_file=SEED))
    classes = [_record(Id="Bow"), _record(Id="Staff")]
    bases = [
        _record(Name="Crude Bow", ItemClass=0),
        _record(Name="Reflecting Staff", ItemClass=1),
    ]
    assert check_bases(snapshot_data, bases, classes)
    cast("dict[str, object]", cast("object", bases[0]))["ItemClass"] = 1
    assert not check_bases(snapshot_data, bases, classes)
    assert "Review base: Widowhail -> Crude Bow (Bow)" in capsys.readouterr().out
    cast("dict[str, object]", cast("object", bases[0]))["ItemClass"] = -1
    with pytest.raises(ValueError, match="ItemClass"):
        expect_result(check_bases(snapshot_data, bases, classes))
    if native is not None:
        assert "ItemClass" in native.reject("unique.bases", str(SEED), bases, classes)
        for i, correct in enumerate([True, False]):
            cast("dict[str,object]", cast("object", bases[0]))["ItemClass"] = i
            assert native("unique.bases", str(SEED), bases, classes) == [
                correct,
                "" if correct else "Review base: Widowhail -> Crude Bow (Bow)",
            ]


@pytest.mark.shared_native
def test_bundled_snapshot_is_a_valid_next_patch_input(native: Native | None) -> None:
    from pypoe.wiki.poe2.uniques import UniquesParser

    merge_base = cast(
        "Callable[[Path], tuple[dict[str, object], dict[str, dict[str, object]]]]",
        vars(snapshot)["_merge_base"],
    )
    data, previous = merge_base(snapshot.SNAPSHOT)
    bundled = UniquesParser(None)
    assert len(previous) == len(bundled.names) == data["count"]
    assert all(any(cast("list[object]", row["explicit_mods"])) for row in previous.values())
    assert bundled.aliases == data.get("aliases", {})
    assert set(bundled.search(None)) == bundled.names
    if native is not None:
        assert native("unique.base", str(snapshot.SNAPSHOT)) == [
            previous,
            bundled.aliases,
            sorted(bundled.names),
        ]


@pytest.fixture
def refresh_backend(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
    capture: tuple[Path, dict[str, str], list[str]],
) -> None:
    """Supply the captured HTML and timestamps on demand, including fetch failures."""
    if native is None:
        return
    from tests._exchange import console, service

    def main(args: list[str]) -> None:
        status = console(
            native,
            "unique.refresh",
            [args, str(SEED)],
            service(
                {
                    "fetch": lambda url: snapshot.fetch(url, None, 0),
                    "replace": lambda source, dest: str(Path(source).replace(Path(dest))),
                }
            ),
        )
        if status:
            raise SystemExit(status)

    monkeypatch.setattr(snapshot, "main", main)
