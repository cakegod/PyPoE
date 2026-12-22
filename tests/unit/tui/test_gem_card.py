"""Gem art follows the selected effect, not an ambiguous article title."""

import json

import pytest

lazy from tests._native import Native

pytest.importorskip("textual")
from pypoe.tui import gem_card as card

_EXPECTED_BONUS_CLASSES = 2
_EXPECTED_WIDTH = 660
_MIN_COLORS = 7


@pytest.mark.shared_native
def test_rending_dash_icon_by_granted_effect(native: Native | None) -> None:
    fields = {
        "metadata_id": "Metadata/Items/Gems/SkillGemRendingDash",
        "skill_id": "RendingDashPlayer",
    }
    active = {"Id": "rending_dash", "row": 1175}
    report = json.dumps(
        {
            "source": {
                "item": {"Id": fields["metadata_id"]},
                "tables": {
                    "GrantedEffects.dat64": [
                        {"ref": {"Id": "RendingDashPlayer"}, "resolved": {"ActiveSkill": active}}
                    ],
                    "ActiveSkills.dat64": [
                        {"ref": {"Id": "unrelated"}},
                        {
                            "ref": active,
                            "fields": {"Icon_DDSFile": "Art/2DArt/SkillIcons/DuelistDash.dds"},
                        },
                    ],
                },
            }
        }
    ).encode()
    icons, covers = card.art_paths(fields, card.icon_path(fields, report))
    assert icons == [
        "art/2dart/skillicons/4k/duelistdash.webp",
        "Art/2DArt/SkillIcons/DuelistDash.webp",
    ]
    assert len(covers) == 1
    assert not card.icon_path(dict(fields, skill_id="UniqueRendingDashPlayer"), report)
    assert not card.art_paths(fields, "Art/2DArt/SkillIcons/../other.dds")[0]
    if native is not None:
        assert native("card.paths", fields, report) == [icons, covers]
        assert native("card.icon", dict(fields, skill_id="UniqueRendingDashPlayer"), report) is None
        assert native("card.art", fields, "Art/2DArt/SkillIcons/../other.dds") == []


@pytest.mark.shared_native
def test_missing_cover_keeps_icon_only_in_header(native: Native | None) -> None:
    fields = {
        "name": "Rending Dash",
        "gem_tags": "Attack, Sword",
        "stat_text": "Consumes the target's [[Blood Loss]] at 10%",
    }
    html = card.document(fields, icon="icon-image", cover="", frame="frame", fonts="")
    assert 'class="cover' not in html
    assert html.count('src="icon-image"') == 1
    assert 'class="icon" src="icon-image"' in html
    assert "target's <u>Blood Loss</u>" in html
    assert "Rending Dash</header>" in html
    assert '<div class="tags"><u>Attack</u>, <u>Sword</u></div>' in html
    if native is not None:
        assert native("card.document", fields, "icon-image", "", "frame", "", "") == html


@pytest.mark.shared_native
def test_hover_card_order_and_escaping(native: Native | None) -> None:
    fields = {
        "name": "Fireball",
        "gem_tags": "Spell, Fire",
        "skill_section1_name": "Projectile",
        "skill_section1_text": "Fire damage",
        "skill_section2_name": "Explosion",
        "skill_section2_text": "Radius",
        "skill_section3_name": "Firebolts",
        "skill_section3_text": "12 projectiles",
        "quality_type1_stat_text": "Bonus 1\nBonus 2",
        "gem_description": "[[Fire|Fire damage]] <script>bad()</script>",
    }
    html = card.document(
        fields, icon="icon", cover="art", frame="header", fonts="", separator="wiki-divider"
    )
    assert 'class="cover" src="art"' in html
    assert "fallback" not in html.split("</style>")[1]
    assert "<u>Fire damage</u>" in html
    assert "<script>" not in html
    assert (
        html.index("<span>Projectile")
        < html.index("Additional Effects")
        < html.index("<span>Explosion")
        < html.index("<span>Firebolts")
    )
    assert html.count('class="bonus"') == _EXPECTED_BONUS_CLASSES
    assert 'src="wiki-divider"' in html
    assert "nth-child" not in html
    assert "<u>Spell</u>, <u>Fire</u>" in html.split("</header>")[1]
    if native is not None:
        assert native("card.document", fields, "icon", "art", "header", "", "wiki-divider") == html


@pytest.mark.shared_native
def test_sixel_palette_retains_near_black_gradient_and_cell_alignment(
    native: Native | None,
) -> None:
    import io

    from PIL import Image

    gradient = (
        Image.linear_gradient("L")
        .point([i // 8 for i in range(256)])
        .convert("RGB")
        .resize((1320, 800))
    )
    data = io.BytesIO()
    gradient.save(data, format="PNG")
    image = card.sixel_image(data.getvalue(), 660, 18)
    assert image.mode == "P"
    assert image.width == _EXPECTED_WIDTH
    assert image.height % 18 == 0
    colors = image.convert("RGB").getcolors()
    assert colors is not None
    assert len(colors) >= _MIN_COLORS
    if native is not None:
        pixels = native("card.palette", data.getvalue(), 660, 18, [])
        assert isinstance(pixels, list)
        assert pixels[:2] == ["P", _EXPECTED_WIDTH]
        assert pixels[2] % 18 == 0
        assert pixels[3] >= _MIN_COLORS


@pytest.mark.shared_native
def test_sixel_keeps_wiki_text_colors_with_competing_artwork(native: Native | None) -> None:
    import io

    from PIL import Image

    # Small foreground swatches must survive even if the cover dominates the palette.
    inks = ["1ba29b", "6e9a97", "8888ff", "ffffff", "baad85", "7f7f7f", "b8daf2"]
    source = Image.effect_mandelbrot((660, 400), (-2, -1, 1, 1), 120).convert("RGB")
    for i, ink in enumerate(inks):
        source.paste("#" + ink, (10 * i, 300, 10 * i + 6, 306))
    data = io.BytesIO()
    source.save(data, format="PNG")
    rgb = card.sixel_image(data.getvalue(), 660, 20).convert("RGB")
    for i, ink in enumerate(inks):
        assert rgb.getpixel((10 * i + 3, 303)) == tuple(bytes.fromhex(ink))
    if native is not None:
        assert (
            native(
                "card.pixels",
                data.getvalue(),
                660,
                20,
                [[10 * i + 3, 303] for i in range(len(inks))],
            )
            == inks
        )
