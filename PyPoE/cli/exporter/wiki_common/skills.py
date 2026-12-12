"""Render translated skill stats without reading any game files."""

from PyPoE.cli.exporter.wiki_common.columns import SkillColumn
from PyPoE.poe.sim.skills import SkillStats


def _write_values(output, prefix, pairs):
    for i, (key, value) in enumerate(pairs, 1):
        output[f"{prefix}stat{i}_id"] = key
        output[f"{prefix}stat{i}_value"] = value


def _lines(lines):
    return "<br>".join(lines).replace("\n", "<br>").replace("\r", "")


def write_summary(output, stats: SkillStats, columns: tuple[SkillColumn, ...], keywords, support):
    for column in columns:
        if column.source not in stats.fields or (column.support_only and not support):
            continue
        value = stats.fields[column.source]
        if column.default is None or value != column.default:
            output["static_" + column.target] = column.format(value)
    _write_values(output, "static_", stats.values)
    output["stat_text"] = keywords(_lines(stats.lines))


def write_level(output, prefix, stats: SkillStats, columns, strip_keywords):
    for column in columns:
        value = stats.fields.get(column.source)
        if value is not None:
            column.write(output, value, prefix)
    if stats.lines:
        output[prefix + "stat_text"] = strip_keywords(_lines(stats.lines))
    _write_values(output, prefix, stats.values)


def write_quality(output, row, translate, keywords, *, restriction=None):
    """Choose the quality translation exposing the most numeric values."""
    ids = [stat["Id"] for stat in row["StatsKeys"]]
    values = row["StatsValuesPermille"]
    if not values:
        return
    magnitudes = [abs(v) for v in values]
    lowest = max(50, min(1000, min(magnitudes)))
    breakpoints = sorted({1000 / v for v in magnitudes if 0 < v < 1000})

    def candidates(divisor):
        return translate(
            tags=ids,
            values=[v / divisor for v in values],
            full_result=True,
            restriction=restriction,
        ).string_instances

    strings = max(
        candidates(25), candidates(lowest), key=lambda group: sum(len(s.tags) for s in group)
    )
    by_id = dict(zip(ids, values))
    lines = []
    for string in strings:
        ranges = [
            (by_id[key] / 1000, by_id[key] / 50) if key in by_id else 0
            for key in string.translation.ids
        ]
        lines.append(
            string.format_string(
                values=ranges, is_range=list(map(bool, ranges)), custom_formatter=str
            ).string
        )

    prefix = "quality_type1_"
    output[prefix + "stat_text"] = keywords(_lines(lines))
    if breakpoints:
        output[prefix + "breakpoints"] = ",".join(map(str, breakpoints))
    _write_values(output, prefix, zip(ids, values))
