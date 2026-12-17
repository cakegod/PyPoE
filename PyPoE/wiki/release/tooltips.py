"""Reconcile generated item text without losing an editor's additions."""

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


def _jewel_update(old: str, new: str) -> bool:
    intro, _, outcomes = new.partition("<br><br>")
    if not intro or not outcomes:
        return False
    if old == intro:
        return True
    # Older pages have no publishing checkpoint. Only change numeric ranges
    # when the jewel names, effects and surrounding markup still match.
    prefix = intro + "<br><br>"
    return old.startswith(prefix) and _ROLL.split(old[len(prefix) :]) == _ROLL.split(outcomes)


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
