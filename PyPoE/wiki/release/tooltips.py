"""Reconcile generated item text without losing an editor's additions."""

import difflib
import re
from dataclasses import dataclass, field

from PyPoE.export.draft import ItemHelp
from PyPoE.wiki.poe2.publishing.article_review import article_diff

TOOLTIPS = ("description", "help_text", "flavour_text")
_BREAK = re.compile(r"<br\s*/?>|\r?\n", re.I)
_ROLL = re.compile(r"\(\d+(?:\.\d+)?[-\u2013\u2014]\d+(?:\.\d+)?\)")


def _visible(text: str) -> str:
    # Links, wrapping and range punctuation alone don't need a review.
    text = re.sub(r"\[\[(?:[^|\]]+\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"(?<=\d)[\u2013\u2014](?=\d)", "-", text)
    return " ".join(_BREAK.sub(" ", text).split())


def _outcome_effects(text: str) -> list[str]:
    """Compare outcome content while ignoring old per-jewel/affix labels."""
    effects: list[str] = []
    for raw in _BREAK.split(text):
        line = " ".join(raw.split())
        if not line:
            continue
        line = re.sub(
            r"^(?:Ruby|Sapphire|Emerald|Diamond|Any Jewel|OR)(?: (?:Prefix|Suffix))?:\s*",
            "",
            line,
        )
        if line not in effects:
            effects.append(line)
    return effects


def _legacy_outcome_block(text: str) -> bool:
    """Old pages expanded identical outcomes or lacked affix labels."""
    lines = [" ".join(line.split()) for line in _BREAK.split(text) if line.strip()]
    if len(lines) < 4:
        return False
    headings = 0
    for line in lines:
        if re.match(r"^(?:Ruby|Sapphire|Emerald|Diamond|Any Jewel|OR)(?::\s*| )", line):
            headings += 1
        if any(char in line for char in "[]{}<>"):
            return False
    return headings >= 4


def _one_character_edit(old: str, new: str) -> bool:
    if old == new:
        return False
    match = difflib.SequenceMatcher(None, old, new, autojunk=False)
    changed = [op for op in match.get_opcodes() if op[0] != "equal"]
    if len(changed) != 1:
        return False
    tag, i1, i2, j1, j2 = changed[0]
    return tag in {"replace", "insert", "delete"} and max(i2 - i1, j2 - j1) == 1


def _jewel_update(old: str, new: str) -> bool:
    intro, _, outcomes = new.partition("<br><br>")
    if not intro or not outcomes:
        return False
    if old == intro:
        return True
    # Older pages have no publishing checkpoint. Only change numeric ranges
    # when the jewel names, effects and surrounding markup still match.
    prefix = intro + "<br><br>"
    if not old.startswith(prefix):
        return False
    old_outcomes = old[len(prefix) :]
    if _ROLL.split(old_outcomes) == _ROLL.split(outcomes):
        return True
    if _outcome_effects(old_outcomes) == _outcome_effects(outcomes):
        return True
    return _legacy_outcome_block(old_outcomes)


@dataclass(slots=True)
class TooltipReview:
    confirmed: dict[str, str] = field(default_factory=dict)
    differences: dict[str, str] = field(default_factory=dict)

    def updates(
        self, before: dict[str, str], after: dict[str, str], *, item_help: ItemHelp
    ) -> set[str]:
        owned = set()
        for key in TOOLTIPS:
            old, new = before.get(key), after.get(key)
            if not old or not new or old == new or _visible(old) == _visible(new):
                continue
            if key == "help_text":
                if old == item_help.expanded:
                    continue
                if old == item_help.inherited:
                    owned.add(key)
                    continue
                if old.startswith(new) and old[len(new) :].strip() == "Shift click to unstack.":
                    owned.add(key)
                    continue
                if _one_character_edit(old, new):
                    owned.add(key)
                    continue
                if (
                    after.get("class_id") == "QuestItem"
                    and len(old) > 20
                    and len(new) > 20
                    and old.endswith(".")
                    and new.endswith(".")
                    and old.split(None, 1)[0] == new.split(None, 1)[0]
                    and not re.search(r"[\[\]{}<>\n]", old)
                ):
                    # Quest item help text is a direct client prose copy. A
                    # plain stale sentence is owned by the export.
                    owned.add(key)
                    continue
            if (
                key == "description"
                and "mushrune" in after.get("tags", "").split(", ")
                and _jewel_update(old, new)
            ) or (
                self.confirmed.get(key) == old and len(_BREAK.split(old)) <= len(_BREAK.split(new))
            ):
                owned.add(key)
            else:
                diff = article_diff(_BREAK.sub("\n", old), _BREAK.sub("\n", new))
                self.differences[key] = f"{key}\n{diff}"
        return owned
