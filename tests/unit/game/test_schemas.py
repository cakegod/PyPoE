import pytest

from PyPoE.game.constants import VERSION
from PyPoE.game.formats.dat import Table
from PyPoE.game.schemas import load, load_for_poe2_patch


@pytest.mark.parametrize("version", [VERSION.STABLE, VERSION.GENERATED, VERSION.POE2])
def test_bundled_schema_references_and_binary_layouts(version):
    spec = load(version=version, validate=True)
    for name in spec:
        Table(name, specification=spec, x64=version == VERSION.POE2)


@pytest.mark.parametrize(
    ("build", "reward_size", "passive_size"),
    [("1.0.0.1", 208, 73), ("1.0.0.2.6", 224, 89), ("1.0.0.2.8", 224, 89)],
)
def test_poe2_client_layouts(build, reward_size, passive_size):
    spec = load_for_poe2_patch(build)
    spec.validate()
    for name, size in {
        "BaseItemTypes": 365,
        "Characters": 672,
        "CharacterMeleeSkills": 48,
        "EndgameMapContentVisualIdentity": 43,
        "VeiledModArt": 104,
        "QuestRewards": reward_size,
        "PassiveSkillQuestStaticRewards": passive_size,
    }.items():
        assert Table(name + ".dat", specification=spec, x64=True).cast_size == size, name
    assert list(spec["Characters.dat"].fields)[50:52] == ["DeadRinger", "Reflection"]
    assert "VeiledModArt.dat" not in load_for_poe2_patch("0.5.5.10")


def test_preview_schemas_are_independent():
    alpha = load(version=VERSION.ALPHA, validate=True)
    beta = load(version=VERSION.BETA, validate=True)
    assert alpha.as_dict() == beta.as_dict()
    table = "BestiaryFamilies.dat"
    assert len(alpha[table].fields) == 13
    assert alpha[table].fields["Id"] is not beta[table].fields["Id"]
    assert load(version=VERSION.BETA, reload=True) is not beta
    assert load(version=VERSION.ALPHA) is alpha
