"""Check projected gem stat tables against client stat rows."""

from collections import Counter
from typing import TYPE_CHECKING, TypedDict, Unpack, final

from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2.gems.checks_rows import (
    add_finding,
    numeric,
    row_raw_list,
    row_records,
)
from pypoe.wiki.poe2.gems.infobox import gem_table_rows
from pypoe.wiki.poe2.skill_stats import Row, projected_level_keys
from pypoe.wiki.skill_progression import StatValues

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


@final
class _StatChecker:
    def __init__(
        self,
        args: Mapping[str, str],
        owner: Row | None,
        primary: Mapping[int, Row],
        quality: Sequence[Row],
        levels: Sequence[int],
    ) -> None:
        self.args = args
        self.owner = owner
        self.primary = primary
        self.quality = quality
        self.levels = levels
        self.findings: list[dict[str, object]] = []

    def run(self) -> list[dict[str, object]]:
        stats = self._read("gem_stats")
        static = stats.pop(0, {})
        if self.owner is not None:
            self._check_owner(self.owner, static, stats)
        if bool(stats) or (bool(static) and not bool(self.levels)):
            add_finding(
                self.findings,
                "error",
                "stats_outside_projection",
                levels=sorted(stats),
                static=bool(static),
            )
        self._check_quality()
        return self.findings

    def _read(self, table: str) -> dict[int, dict[str, str]]:
        groups: dict[int, dict[str, str]] = {}
        for group, slot, stat, amount in gem_table_rows(table, self.args.get(table, ""))[1:]:
            values = groups.setdefault(int(group), {})
            if stat in values:
                add_finding(
                    self.findings,
                    "error",
                    "duplicate_stat",
                    table=table,
                    group=group,
                    stat=stat,
                )
            if int(slot) != len(values) + 1:
                add_finding(
                    self.findings,
                    "error",
                    "wrong_stat_slot",
                    table=table,
                    group=group,
                    slot=slot,
                )
            values[stat] = amount
        return groups

    def _compare(
        self,
        table: str,
        group: int,
        expected: Mapping[str, object],
        actual: Mapping[str, str],
    ) -> None:
        for stat in sorted(expected.keys() | actual.keys()):
            # The wiki projection omits zero contributions, but a reported zero
            # still needs a matching source stat. Never default an unknown ID to 0.
            want = expected.get(stat)
            if want == 0 and stat not in actual:
                continue
            found = actual.get(stat)
            if not numeric(found, want):
                add_finding(
                    self.findings,
                    "error",
                    "wrong_stat_value",
                    table=table,
                    group=group,
                    stat=stat,
                    expected=want,
                    actual=found,
                )

    def _check_vector(
        self, row: Row, ids: str, amounts: str
    ) -> tuple[Sequence[object], Sequence[object]]:
        raw_stats = row_raw_list(row, ids)
        raw_values = row_raw_list(row, amounts)
        if len(raw_stats) != len(raw_values) or None in raw_stats or None in raw_values:
            self.findings.append(
                {
                    "severity": "review",
                    "check": "unresolved_stat_vector",
                    "field": ids,
                    "stats": len(raw_stats),
                    "values": len(raw_values),
                }
            )
        return raw_stats, raw_values

    def _check_owner(
        self, owner: Row, static: dict[str, str], stats: dict[int, dict[str, str]]
    ) -> None:
        implicit = Counter(game_id(stat) for stat in row_records(owner, "ImplicitStats"))
        if bool(duplicates := sorted(stat for stat, count in implicit.items() if count > 1)):
            self.findings.append(
                {"severity": "review", "check": "repeated_implicit_flags", "stats": duplicates}
            )
        _ = self._check_vector(owner, "ConstantStats", "ConstantStatsValues")
        base = StatValues.from_set(owner)
        for level in self.levels:
            row = self.primary[level]
            _ = self._check_vector(row, "FloatStats", "BaseResolvedValues")
            _ = self._check_vector(row, "AdditionalStats", "AdditionalStatsValues")
            dynamic = stats.pop(level, {})
            for stat in sorted(static.keys() & dynamic.keys()):
                add_finding(
                    self.findings,
                    "error",
                    "duplicate_stat",
                    table="gem_stats",
                    group=level,
                    stat=stat,
                )
            self._compare("gem_stats", level, base.at_level(row).values, static | dynamic)

    def _check_quality(self) -> None:
        # Only the standard quality vector belongs in the numeric wiki group.
        # Alternate stats have their own targets and may contribute tooltip text.
        bonuses: dict[str, int] = {}
        for row in self.quality:
            _ = self._check_vector(row, "AltStats", "AltStatValuesPermille")
            stats, values = self._check_vector(row, "Stats", "StatsValuesPermille")
            for stat, value in zip(stats, values, strict=False):
                if stat is not None and isinstance(value, int):
                    key = game_id(stat)
                    if key in bonuses:
                        add_finding(self.findings, "error", "ambiguous_quality_stat", stat=key)
                    bonuses[key] = value
        exported = self._read("gem_quality_stats")
        self._compare("gem_quality_stats", 1, bonuses, exported.pop(1, {}))
        if bool(exported):
            add_finding(
                self.findings, "error", "unexpected_quality_groups", groups=sorted(exported)
            )


class _LevelOptions(TypedDict, total=False):
    support: bool
    fixed_level: int | None


def check_stats(
    args: Mapping[str, str],
    owner: Row | None,
    primary: Mapping[int, Row],
    quality: Sequence[Row],
    **options: Unpack[_LevelOptions],
) -> list[dict[str, object]]:
    """
    Check both directions, including omitted stats and level-zero (static) values.

    Returns:
        The computed value.
    """
    return _StatChecker(
        args, owner, primary, quality, projected_level_keys(primary, **options)
    ).run()
