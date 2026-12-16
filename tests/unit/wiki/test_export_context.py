"""Readers, selectors and caches belong to one game and build."""

from dataclasses import replace

import pytest

from PyPoE.export.catalog import RESOURCES, SCOPES
from PyPoE.export.context import DataContext, active_data, use_data_context
from PyPoE.export.jobs import release_jobs
from PyPoE.export.options import BuilderOptions
from PyPoE.game.formats.identity import Language
from PyPoE.wiki.parser_base import get_language


def test_each_operation_owns_its_build_and_language(tmp_path):
    one = DataContext(str(tmp_path), Language("French"), "3.30.0.9.2", game=1)
    two = DataContext(str(tmp_path), Language("English"), "1.0.0.4.3", game=2)
    other = DataContext(str(tmp_path), Language("English"), "1.0.0.1", game=2)
    assert one.specification is not two.specification
    assert one.rr is not two.rr and two.rr is not other.rr
    assert one.translation_cache().sequel == 1
    assert two.translation_cache().sequel == 2
    assert two.translation_cache() is not other.translation_cache()
    with use_data_context(one):
        assert active_data() is one
        with pytest.raises(RuntimeError, match="interrupted English"), use_data_context(two):
            raise RuntimeError(f"interrupted {get_language()}")
        assert get_language() == "French"
    assert active_data() is None


@pytest.mark.parametrize("game", [1, 2])
def test_exporter_rejects_other_game_before_opening_files(game):
    command = RESOURCES["area"].command(game, "by_rowid")
    with pytest.raises(ValueError, match=f"PoE {game}"):
        command.open(
            ".", BuilderOptions(game=game), DataContext(".", Language("English"), game=3 - game)
        )


def test_comparison_scope_changes_selection_without_expanding_release():
    args = BuilderOptions(start=100)
    assert replace(args, start=0).start == 0
    assert args.start == 100
    [job] = release_jobs({"implicit"})
    scope = SCOPES["implicit"]
    assert job.command.action.__name__ == scope.action
    assert scope.create_only and job.topic == "mods"
    assert all(other.command != job.command for other in release_jobs())


def test_poe1_wiki_jobs_select_only_the_requested_builders():
    from PyPoE.export.catalog import MODULES
    from PyPoE.export.jobs import poe1_jobs

    assert len(list(poe1_jobs())) == 25
    assert [job.name for job in poe1_jobs({"gems", "items", "passives"})] == [
        "items",
        "passives",
        "alt-passives",
    ]
    assert [job.name for job in poe1_jobs({"modules"})] == ["lua-" + k for k in MODULES[1]]
    assert len(MODULES[1]) == 13
    assert not list(poe1_jobs({"implicit", "ascendancies", "data"}))


def test_independent_defence_bounds_need_evidence_for_both_sides():
    from PyPoE.wiki.numeric import validate_item

    armour = {"armour_min": "3", "armour_max": "9"}
    validate_item({}, armour, game=1)
    with pytest.raises(ValueError, match="armour range"):
        validate_item({}, armour, game=2)
    partial = {"armour_max": "11"}
    with pytest.raises(ValueError, match="No client evidence"):
        validate_item(armour, partial, game=1)
    validate_item(armour, partial, frozenset({"armour_min"}), game=1)
    with pytest.raises(ValueError, match="conflicting"):
        validate_item({}, armour, frozenset({"armour_min"}), game=1)


def test_two_candidate_titles_share_frozen_content_and_a_stable_variant():
    from PyPoE.export.render import ExporterResult

    original = {"base_item_id": "Metadata/Items/Fire", "skill_id": "Fire1", "name": "Fire"}
    pages = ExporterResult()
    for skill in ("Fire1", "Fire2"):
        original["skill_id"] = skill
        pages.add_template(
            1,
            "gem",
            original,
            BuilderOptions(game=1),
            title="Fire",
            alternatives=["Fire (gem)"],
            out_file=skill + ".txt",
        )
    first, second = pages
    assert first.titles == second.titles == ("Fire", "Fire (gem)")
    assert first.identity == ("gems", "Metadata/Items/Fire#Fire1")
    assert first.identity != second.identity
    assert first.fields and first.fields["skill_id"] == "Fire1"
    assert "Fire2" not in first.text and "Fire1" in first.text
