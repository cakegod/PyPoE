"""Tests for base-item completeness and identity invariants."""

from collections import UserDict
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

import pytest

from pypoe.export.draft import Draft, ItemKey
from pypoe.wiki.poe2.item_audit import ItemAudit, audit_base_items

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

TWO = 2


class Row(UserDict[str, object]):
    rowid: int

    def __init__(self, data: Mapping[str, object] | None = None, *, rowid: int = 0) -> None:
        super().__init__(data or {})
        self.rowid = rowid


class Table:
    _rows: list[Row]

    def __init__(
        self,
        rows: Sequence[Row] = (),
        *,
        indexes: dict[str, dict[object, object]] | None = None,
    ) -> None:
        self._rows = list(rows)
        self._indexes: dict[str, dict[object, object]] = indexes or {}

    def __iter__(self) -> Iterator[Row]:
        return iter(self._rows)

    def __getitem__(self, item: int) -> Row:
        return self._rows[item]

    @property
    def index(self) -> dict[str, dict[object, object]]:
        return self._indexes

    def ensure_index(self, column: str) -> None:
        if column not in self._indexes:
            self._indexes[column] = {}


@dataclass
class Context:
    rr: object
    it: object


def _row(name: str, path: str, item_class: str, *, rowid: int = 0) -> Row:
    return Row(
        {
            "Name": name,
            "Id": "Metadata/Items/Test/" + path,
            "ItemClass": {"Id": item_class},
            "Width": 1,
            "Height": 1,
            "FlavourText": None,
            "DropLevel": 1,
            "InheritsFrom": "Metadata/Items/Test/Base",
            "TagsKeys": [],
            "Implicit_Mods": [],
            "ModDomain": 1,
        },
        rowid=rowid,
    )


def _draft(name: str, path: str, item_class: str, *, hold: str = "") -> Draft:
    metadata = "Metadata/Items/Test/" + path
    text = "{{Item|name=" + name + "|class_id=" + item_class + "|metadata_id=" + metadata + "}}"
    return Draft("items", name, text, ItemKey(metadata), hold=hold)


def context(
    rows: Sequence[Row],
    *,
    tables: Mapping[str, object] | None = None,
    definitions: Mapping[str, object] | None = None,
) -> Context:
    rr: dict[str, object] = {"BaseItemTypes.dat64": Table(rows)}
    rr.update(tables or {})
    return Context(rr, definitions or {})


def issue_codes(audit: ItemAudit) -> list[str]:
    return [issue.code for issue in audit.issues]


row = _row
draft = _draft


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_clean_item_export_has_full_accounting() -> None:
    item = row("Test Ring", "Ring", "Ring")
    audit = audit_base_items(context([item]), [draft("Test Ring", "Ring", "Ring")], [])
    assert audit.clean
    assert (audit.total_rows, audit.visible_rows, audit.drafts, audit.skipped) == (
        1,
        1,
        1,
        0,
    )
    assert audit.as_dict()["clean"] is True
    assert issue_codes(audit) == []


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_visible_row_without_draft_or_skip_is_reported() -> None:
    item = row("Missing Draft", "Missing", "Ring")
    audit = audit_base_items(context([item]), [], [])
    assert not audit.clean
    assert issue_codes(audit) == ["unaccounted_row"]


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_skipped_row_and_source_contract_are_deduplicated() -> None:
    item = row("Test Key", "TestKey", "Currency")
    metadata = str(item["Id"])
    ctx = context(
        [item],
        tables={"CurrencyItems.dat64": Table(indexes={"BaseItemType": {}})},
    )
    audit = audit_base_items(
        ctx,
        [draft("Test Key", "TestKey", "Currency")],
        [("items", "Test Key", f"No matching CurrencyItems.dat64 record for {metadata}")],
    )
    assert set(issue_codes(audit)) == {"missing_join", "drafted_and_skipped"}
    assert issue_codes(audit).count("missing_join") == 1
    missing = next(issue for issue in audit.issues if issue.code == "missing_join")
    assert missing.metadata_id == metadata
    assert "CurrencyItems.dat64" in missing.detail


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_duplicate_identity_and_page_title_are_reported() -> None:
    first = row("Same Name", "A", "Ring", rowid=0)
    second = row("Same Name", "A", "Ring", rowid=1)
    ctx = context([first, second])
    audit = audit_base_items(ctx, [draft("Same Name", "A", "Ring")], [])
    assert "duplicate_source_identity" in issue_codes(audit)
    # The single matching metadata ID covers both rows; the duplicate source ID
    # remains a separate invariant failure.
    assert audit.issues[0].code == "duplicate_source_identity"


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_duplicate_page_title_is_reported_for_automatic_drafts() -> None:
    first = row("First", "A", "Ring", rowid=0)
    second = row("Second", "B", "Ring", rowid=1)
    d1 = draft("First", "A", "Ring")
    d2 = draft("Second", "B", "Ring")
    d2 = Draft("items", "First", d2.text, d2.key)
    audit = audit_base_items(context([first, second]), [d1, d2], [])
    assert "duplicate_page_title" in issue_codes(audit)


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_quest_component_on_stackable_currency_uses_quest_class() -> None:
    item = row("Sanguar Resin", "LowQuest", "StackableCurrency")
    metadata = str(item["Id"])
    ctx = context(
        [item],
        tables={"CurrencyItems.dat64": Table(indexes={"BaseItemType": {0: [object()]}})},
        definitions={
            metadata + ".it": {
                "Base": {"tag": {"quest_item": True}},
                "Quest": {"grant_flag": "Held", "remove_flag": "Used"},
            }
        },
    )
    audit = audit_base_items(ctx, [draft("Sanguar Resin", "LowQuest", "QuestItem")], [])
    assert audit.clean


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_optional_currency_section_skips_currency_join_requirement() -> None:
    item = row("Local Key", "LocalKey", "InstanceLocalItem")
    metadata = str(item["Id"])
    ctx = context(
        [item],
        tables={"CurrencyItems.dat64": Table(indexes={"BaseItemType": {}})},
        definitions={metadata + ".it": {"Base": {}, "Quest": {}}},
    )
    audit = audit_base_items(ctx, [draft("Local Key", "LocalKey", "InstanceLocalItem")], [])
    assert audit.clean


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_generic_omen_currency_join_is_reported_but_reviewed_exception_is_allowed() -> None:
    omen = row("Omen", "Omen", "Omen")
    ctx = context(
        [omen],
        tables={"CurrencyItems.dat64": Table(indexes={"BaseItemType": {}})},
    )
    audit = audit_base_items(ctx, [draft("Omen", "Omen", "Omen")], [])
    assert issue_codes(audit) == ["missing_join"]

    metadata = "Metadata/Items/Currency/OmenRecombination"
    reviewed = row("Omen of Recombination", "OmenRecombination", "Omen")
    reviewed["Id"] = metadata
    rd = Draft(
        "items",
        "Omen of Recombination",
        "{{Item|name=Omen of Recombination|class_id=Omen|metadata_id=" + metadata + "}}",
        ItemKey(metadata),
    )
    audit = audit_base_items(context([reviewed], tables={"CurrencyItems.dat64": Table()}), [rd], [])
    assert audit.clean


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_present_currency_joins_do_not_read_exemption_sources() -> None:
    class NoExemptionReads(UserDict[str, object]):
        @override
        def __getitem__(self, key: str) -> object:
            assert not key.endswith(".it"), key
            assert key != "SoulCores.dat64"
            return super().__getitem__(key)

    rows = [row("Orb", "Orb", "Currency"), row("Core", "Core", "SoulCore", rowid=1)]
    tables = NoExemptionReads(
        {
            "BaseItemTypes.dat64": Table(rows),
            "CurrencyItems.dat64": Table(indexes={"BaseItemType": {0: [object()], 1: [object()]}}),
        }
    )
    drafts = [draft("Orb", "Orb", "Currency"), draft("Core", "Core", "SoulCore")]
    assert audit_base_items(Context(tables, tables), drafts).clean


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_soulcore_currency_join_requires_data_evidence_or_reviewed_exception() -> None:
    core = row("Core", "Core", "SoulCore")
    ctx = context(
        [core],
        tables={
            "CurrencyItems.dat64": Table(indexes={"BaseItemType": {}}),
            "SoulCores.dat64": Table(indexes={"BaseItemType": {0: [{"Limit": {"Id": "Regular"}}]}}),
        },
    )
    audit = audit_base_items(ctx, [draft("Core", "Core", "SoulCore")], [])
    assert issue_codes(audit) == ["missing_join"]

    ancient = context(
        [core],
        tables={
            "CurrencyItems.dat64": Table(indexes={"BaseItemType": {}}),
            "SoulCores.dat64": Table(
                indexes={"BaseItemType": {0: [{"Limit": {"Id": "AncientAugment"}}]}}
            ),
        },
    )
    assert audit_base_items(ancient, [draft("Core", "Core", "SoulCore")], []).clean

    metadata = "Metadata/Items/SoulCores/RuneOlrothsLegacyKingsguard"
    legacy = row("Legacy of Kingsguard", "Legacy", "SoulCore")
    legacy["Id"] = metadata
    ld = Draft(
        "items",
        "Legacy of Kingsguard",
        "{{Item|name=Legacy of Kingsguard|class_id=SoulCore|metadata_id=" + metadata + "}}",
        ItemKey(metadata),
    )
    ctx = context([legacy], tables={"CurrencyItems.dat64": Table(indexes={"BaseItemType": {}})})
    assert audit_base_items(ctx, [ld], []).clean


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_missing_required_attribute_and_missing_table_are_reported() -> None:
    weapon = row("Test Bow", "Bow", "Bow")
    ctx = context(
        [weapon],
        tables={"AttributeRequirements.dat64": Table(indexes={"BaseItemType": {}})},
    )
    audit = audit_base_items(
        ctx,
        [draft("Test Bow", "Bow", "Bow", hold="Incomplete liquid emotion outcomes: missing")],
        [],
    )
    assert set(issue_codes(audit)) == {"missing_join", "held_draft"}
    missing_table = context([weapon])
    audit = audit_base_items(missing_table, [draft("Test Bow", "Bow", "Bow")], [])
    assert issue_codes(audit) == ["missing_join"]

    metadata = "Metadata/Items/Weapons/OneHandWeapons/OneHandMaces/FourOneHandMace14"
    reviewed = row("Kalguuran Forgehammer", "Mace", "One Hand Mace")
    reviewed["Id"] = metadata
    rd = Draft(
        "items",
        "Kalguuran Forgehammer",
        "{{Item|name=Kalguuran Forgehammer|class_id=One Hand Mace|metadata_id=" + metadata + "}}",
        ItemKey(metadata),
    )
    audit = audit_base_items(context([reviewed]), [rd], [])
    assert audit.clean


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_missing_quest_table_is_reported_not_treated_as_empty() -> None:
    item = row("Quest Key", "QuestKey", "QuestItem")
    audit = audit_base_items(context([item]), [draft("Quest Key", "QuestKey", "QuestItem")], [])
    assert issue_codes(audit) == ["missing_join"]


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_blank_name_is_visible_and_unknown_draft_identity_reported() -> None:
    named = row("Named", "Named", "Ring")
    unnamed = row("", "Unnamed", "Ring", rowid=1)
    ctx = context([named, unnamed])
    audit = audit_base_items(
        ctx,
        [draft("Named", "Named", "Ring"), draft("Other", "Unknown", "Ring")],
        [("items", str(unnamed["Id"]), "The client has no item name")],
    )
    codes = issue_codes(audit)
    assert set(codes) == {"blank_name", "unknown_draft_identity"}
    assert audit.visible_rows == TWO
    assert audit.excluded_rows == 0
    assert audit.skipped == 1


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_missing_base_table_is_not_a_clean_audit() -> None:
    ctx = Context({}, {})
    drafts = [
        draft("Item", "Item", "Ring", hold="Incomplete liquid emotion outcomes: missing"),
        Draft("gems", "Gem", "{{Item|name=Gem}}", None, game=2),
        Draft("items", "Poe 1", "{{Item|name=Poe 1}}", None, game=1),
    ]
    audit = audit_base_items(
        ctx, drafts, [("items", "Skipped", "No matching CurrencyItems.dat64 record")]
    )
    assert not audit.clean
    assert issue_codes(audit) == ["missing_join"]
    assert (audit.drafts, audit.skipped, audit.held) == (1, 1, 1)


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_malformed_soulcore_rows_do_not_raise() -> None:
    core = row("Core", "Core", "SoulCore")
    for bad_base in (None, 123):
        ctx = context(
            [core],
            tables={
                "CurrencyItems.dat64": Table(indexes={"BaseItemType": {}}),
                "SoulCores.dat64": Table(
                    [Row({"BaseItemType": bad_base, "Limit": {"Id": "AncientAugment"}})]
                ),
            },
        )
        audit = audit_base_items(ctx, [draft("Core", "Core", "SoulCore")], [])
        assert issue_codes(audit) == ["missing_join"]


@pytest.mark.shared_native("item.audit_base_items")
@pytest.mark.usefixtures("check_native_calls")
def test_duplicate_draft_identity_is_reported() -> None:
    item = row("Test Ring", "Ring", "Ring")
    first = draft("Test Ring", "Ring", "Ring")
    second = Draft("items", "Other Title", first.text, first.key)
    audit = audit_base_items(context([item]), [first, second], [])
    assert not audit.clean
    assert "duplicate_draft_identity" in issue_codes(audit)
